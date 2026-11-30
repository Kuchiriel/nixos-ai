#!/usr/bin/env python3
"""F15-fix: provar equivalencia do decode incremental com o forward real."""
from __future__ import annotations
import argparse, json, torch
from pathlib import Path
SRC = Path("/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py")

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--d",type=int,default=320)
    ap.add_argument("--device",default="cuda"); ap.add_argument("--mode",default="last")
    ap.add_argument("--out",required=True); a=ap.parse_args()
    import runpy
    ScaleLM=runpy.run_path(str(SRC))["ScaleLM"]
    torch.manual_seed(3)
    model=ScaleLM(65,a.d,"loop_spec").to(a.device); model.eval()
    ids=torch.randint(0,65,(1,12)).to(a.device)
    with torch.no_grad():
        full=model(ids)[0,-1,:].float()
        state={"caches":{},"u":None}
        for pos in range(12):
            out=model.forward_cached(ids[:,pos:pos+1],pos,state,a.mode)
        cached=out[0,0,:].float()
        diff=float((full-cached).abs().max())
    r={"mode":a.mode,"max_logit_diff":diff,"pass":diff<1e-3}
    Path(a.out).write_text(json.dumps(r,indent=2)+"\n")
    print("RESULT "+json.dumps(r),flush=True)

if __name__=="__main__": raise SystemExit(main())
