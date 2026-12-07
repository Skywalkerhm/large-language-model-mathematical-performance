import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\run_readerplus_prm_pilot.py")
t=p.read_text(encoding="utf-8")
t=t.replace('    ap.add_argument("--alpha", type=float, default=0.70)','    ap.add_argument("--alpha", type=float, default=0.90)\n    ap.add_argument("--prm-checkpoint", type=str, default="")',1)
t=t.replace('    prm = RationalePRMVerifier()','    prm = RationalePRMVerifier(args.prm_checkpoint or None)',1)
t=t.replace('"config": {"samples": args.samples, "alpha": args.alpha,','"config": {"samples": args.samples, "alpha": args.alpha, "prm_checkpoint": args.prm_checkpoint,',1)
p.write_text(t,encoding='utf-8')
print('patched pilot prm checkpoint')
