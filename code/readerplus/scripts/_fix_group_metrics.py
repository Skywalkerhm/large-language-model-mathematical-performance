import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\train_candidate_conditioned_prm.py")
t=p.read_text(encoding="utf-8")
old='''def group_metrics(state, probs, indices):
    groups = defaultdict(list)
    for i in indices:
        groups[state["ids"][i]].append(i)
    prm_correct = 0; verdict_correct = 0
    for qid, idxs in groups.items():
        prm_best = max(idxs, key=lambda i: probs[i])
        prm_correct += int(state["labels"][prm_best].item() == 1.0)
        correct = [i for i in idxs if state["verdicts"][i] == "CORRECT"]
        verdict_best = max(correct, key=lambda i: probs[i]) if correct else max(idxs, key=lambda i: probs[i])
        verdict_correct += int(state["labels"][verdict_best].item() == 1.0)
    n = len(groups)
    return {"questions": n, "prm_selection_accuracy": prm_correct / n,
            "verdict_selection_accuracy": verdict_correct / n}'''
new='''def group_metrics(state, probs, indices):
    groups = defaultdict(list)
    for pos, i in enumerate(indices):
        groups[state["ids"][i]].append(pos)
    prm_correct = 0; verdict_correct = 0
    for qid, positions in groups.items():
        best_pos = max(positions, key=lambda p: probs[p])
        best_i = indices[best_pos]
        prm_correct += int(state["labels"][best_i].item() == 1.0)
        correct = [p for p in positions if state["verdicts"][indices[p]] == "CORRECT"]
        vpos = max(correct, key=lambda p: probs[p]) if correct else best_pos
        verdict_correct += int(state["labels"][indices[vpos]].item() == 1.0)
    n = len(groups)
    return {"questions": n, "prm_selection_accuracy": prm_correct / n,
            "verdict_selection_accuracy": verdict_correct / n}'''
if old not in t: raise SystemExit('group_metrics anchor missing')
t=t.replace(old,new,1)
p.write_text(t,encoding='utf-8')
print('patched group metrics')
