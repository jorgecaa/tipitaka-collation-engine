"""Observe Ps 1.1 cell transformations without changing their return values."""
import resource,json,time
from foureditions.research.word_address import measure as m

def main():
    resource.setrlimit(resource.RLIMIT_AS, (2_000_000_000, 2_000_000_000))
    c=m.collate
    changes=[]
    for name in ('_merge_orphans','_additions'):
     original=getattr(c,name)
     def wrap(rows,jb,witnesses,*args,_fn=original,_name=name,**kwargs):
      before={w:[v for row in rows for v in row[j].split()] for j,w in enumerate(witnesses)}
      result=_fn(rows,jb,witnesses,*args,**kwargs)
      for j,w in enumerate(witnesses):
       after=[v for row in rows for v in row[j].split()]
       if before[w]!=after:
        import difflib
        diff=[{'tag':tag,'before_start':a,'after_start':b,'before':before[w][a:aa],'after':after[b:bb]} for tag,a,aa,b,bb in difflib.SequenceMatcher(None,before[w],after,autojunk=False).get_opcodes() if tag!='equal']
        changes.append({'function':_name,'witness':w,'before':len(before[w]),'after':len(after),'diff':diff})
      return result
     setattr(c,name,wrap)
    u,i=m._units_and_index('Ps 1.1')
    r,report=m.addresses(u,i)
    open(m.os.path.join(m.OUT_DIR, 'ps_transform_trace.json'),'w').write(json.dumps({'changes':changes,'report':report},ensure_ascii=False,indent=2)+'\n')
    print('trace done',len(changes))


if __name__ == '__main__':
    main()
