"""Run only against a dedicated synthetic target. Credentials are read from environment."""
import argparse
import concurrent.futures
import json
import math
import os
import statistics
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError, URLError


def request(base,path,token=None,data=None):
    body=json.dumps(data).encode() if data is not None else None
    headers={"Content-Type":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    start=time.perf_counter()
    try:
        with urlopen(Request(base+path,data=body,headers=headers),timeout=30) as response:
            result=json.loads(response.read())
            code=response.status
    except HTTPError as exc:
        result={}
        code=exc.code
    except (URLError, TimeoutError, OSError):
        result={}
        code=599
    return code,result,(time.perf_counter()-start)*1000


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base",required=True)
    parser.add_argument("--balance",required=True,type=int)
    parser.add_argument("--requests-per-endpoint",type=int,default=200)
    parser.add_argument("--output",default="load-results.json")
    args=parser.parse_args()
    if args.requests_per_endpoint < 1:parser.error("--requests-per-endpoint must be positive")
    base=args.base.rstrip("/")
    code,data,_=request(base,"/api/auth/login/",data={
        "username":os.environ["LOAD_USERNAME"],"password":os.environ["LOAD_PASSWORD"],
    })
    if code!=200:raise SystemExit("Load account login failed.")
    token=data["access"]
    workload=[
        ("list","/api/products/?search=LOAD",None),
        ("detail",f"/api/stock/{args.balance}/",None),
        ("write",f"/api/stock/{args.balance}/receipts/",{"quantity":1}),
    ]
    results={}
    for name,path,payload in workload:
        for _ in range(10):request(base,path,token,payload)
        elapsed_start=time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            outcomes=list(pool.map(lambda _:request(base,path,token,payload),range(args.requests_per_endpoint)))
        times=sorted(row[2] for row in outcomes)
        errors=sum(code>=400 for code,_,_ in outcomes)
        results[name]={"median_ms":statistics.median(times),"throughput_rps":len(times)/(time.perf_counter()-elapsed_start),"requests":len(times),"concurrency":20,"errors":errors,
                       "p95_ms":times[math.ceil(.95*len(times))-1],"mean_ms":statistics.mean(times),
                       "passes_target":errors==0 and times[math.ceil(.95*len(times))-1]<500}
    with open(args.output,"w") as output:json.dump(results,output,indent=2)
    print(json.dumps(results,indent=2))
    if not all(result["passes_target"] for result in results.values()):
        raise SystemExit("Performance acceptance failed; inspect recorded latency/errors.")


if __name__=="__main__":main()
