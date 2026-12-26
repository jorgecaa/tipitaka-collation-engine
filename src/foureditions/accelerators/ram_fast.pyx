# cython: language_level=3, boundscheck=False, wraparound=False
"""ram_fast -- files kept in memory, with libc and nothing of Python in between (Jorge, 2026-12-26).

`hold` maps a file with all its pages read in and keeps the mapping while the process lives: the
three workers that open the file later read those same pages, not the disk, and nothing is copied.
`copy` writes a file into `/dev/shm`, inside the kernel (`sendfile`). `config.ram` uses both.
"""
from libc.errno cimport errno, EINTR
from libc.stdio cimport rename
from posix.fcntl cimport open as c_open, O_RDONLY, O_WRONLY, O_CREAT, O_EXCL, O_CLOEXEC
from posix.mman cimport mmap, mlock, MAP_FAILED, MAP_SHARED, PROT_READ
from posix.stat cimport struct_stat, fstat
from posix.types cimport off_t
from posix.unistd cimport close, unlink

import os

cdef extern from "<sys/mman.h>" nogil:
    int MAP_POPULATE

cdef extern from "<sys/sendfile.h>" nogil:
    ssize_t sendfile(int out, int in_, off_t *offset, size_t count)

cdef extern from "<sys/vfs.h>" nogil:
    cdef struct c_statfs "statfs":
        long f_type
    int statfs(const char *path, c_statfs *buf)

cdef enum:
    TMPFS = 0x01021994
    RAMFS = 0x858458f6


cdef object _failure(path):
    return OSError(errno, os.strerror(errno), path)


def in_memory(path) -> bool:
    """Is the file in a file system that lives in memory (tmpfs, ramfs)?"""
    cdef bytes name = os.fsencode(path)
    cdef c_statfs s
    if statfs(name, &s) != 0:
        raise _failure(path)
    return (<unsigned long>s.f_type & 0xffffffff) in (TMPFS, RAMFS)


def hold(path) -> tuple:
    """Read the whole file into memory and keep it mapped. `(bytes, whether it is locked there)`:
    without the right to lock, the kernel may still drop pages when memory runs out."""
    cdef bytes name = os.fsencode(path)
    cdef const char *c = name
    cdef struct_stat s
    cdef void *p
    cdef int fd, locked = 0
    with nogil:
        fd = c_open(c, O_RDONLY | O_CLOEXEC)
    if fd < 0:
        raise _failure(path)
    try:
        if fstat(fd, &s) != 0:
            raise _failure(path)
        if s.st_size == 0:
            return 0, True
        with nogil:
            p = mmap(NULL, s.st_size, PROT_READ, MAP_SHARED | MAP_POPULATE, fd, 0)
            if p != MAP_FAILED:
                locked = mlock(p, s.st_size) == 0
        if p == MAP_FAILED:
            raise _failure(path)
        return s.st_size, bool(locked)
    finally:
        close(fd)


def copy(source, target) -> int:
    """Copy `source` to `target`, that appears whole or not at all. The bytes copied."""
    cdef bytes a = os.fsencode(source), b = os.fsencode(target)
    cdef bytes part = b + b'.' + str(os.getpid()).encode()
    cdef const char *part_c = part
    cdef struct_stat s
    cdef int i, o
    cdef ssize_t n
    cdef off_t done = 0
    i = c_open(a, O_RDONLY | O_CLOEXEC)
    if i < 0:
        raise _failure(source)
    try:
        if fstat(i, &s) != 0:
            raise _failure(source)
        o = c_open(part_c, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0o644)
        if o < 0:
            raise _failure(target)
        try:
            while done < s.st_size:
                with nogil:
                    n = sendfile(o, i, &done, s.st_size - done)
                if n < 0 and errno == EINTR:
                    continue
                if n < 0:
                    raise _failure(target)
                if n == 0:
                    raise OSError(f'{source}: it became shorter while it was copied')
        except BaseException:
            unlink(part_c)
            raise
        finally:
            close(o)
        os.utime(part, ns=(os.stat(source).st_atime_ns, os.stat(source).st_mtime_ns))
        if rename(part_c, b) != 0:
            error = _failure(target)
            unlink(part_c)
            raise error
        return done
    finally:
        close(i)
