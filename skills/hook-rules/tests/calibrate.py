"""How often does the script invent a rule, and how often does it miss a real one? Takes about two minutes."""
import copy, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
from multiprocessing import Pool
sys.path.insert(0,os.path.join(HERE,'..','scripts')); import hooks
hooks.SHUFFLES=1000
B=('starbucks','nespresso','ikea','costco','dunkin','mcdonald')
base=hooks.read_csv(os.path.join(HERE,'..','examples','coffee-first.csv'))
for v in base: v['known_name']='yes' if any(b in v['hook'].lower() for b in B) else 'no'
def one(a):
    seed,lift=a; r=random.Random(seed); vs=copy.deepcopy(base)
    for v in vs: v['views']={'views':round(r.lognormvariate(8,1.0)*(lift if v['known_name']=='yes' else 1))}
    res=hooks.analyse(vs)[0]; k='names someone or something the viewer already knows'
    return (any(x['status']=='proven' for x in res.values()), sum(x['status']=='hint' for x in res.values()), res[k]['status'])
if __name__=='__main__':
    with Pool(8) as p:
        for lift,n in ((1,480),(2,160),(3.5,160)):
            o=p.map(one,[(i,lift) for i in range(n)],chunksize=4)
            print(f'lift x{lift}: runs {n}, any proven {sum(x[0] for x in o)/n:.1%}, any hint {sum(x[1]>0 for x in o)/n:.1%}, planted proven {sum(x[2]=="proven" for x in o)/n:.0%}, planted hint {sum(x[2]=="hint" for x in o)/n:.0%}')
