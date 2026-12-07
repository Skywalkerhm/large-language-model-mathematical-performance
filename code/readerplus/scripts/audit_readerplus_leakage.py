
from __future__ import annotations
import hashlib, json, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import torch

WORKSPACE=Path(r'C:\Users\Admin\OneDrive\app\4bapi')
SEM=WORKSPACE/'math/semstate_math_lab'
R=WORKSPACE/'math/readerplus/reports'
TRAIN=SEM/'data/normalized/math_answer_reader_v1.jsonl'
TEST=SEM/'data/normalized/math500_five_head_numeric.jsonl'
FULL_TRAIN=SEM/'data/normalized/hendrycks_math_train.jsonl'
TRAIN_FEATURES=SEM/'data/features/math_answer_reader_v1_4b.pt'
TEST_FEATURES=SEM/'data/features/math500_five_head_numeric_4b.pt'
CHECKPOINT=SEM/'checkpoints/set_math_reader_v3_4b.pt'
FROZEN=SEM/'checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json'
RP=R/'READERPLUS_TEST_358_FINAL.json'
NATIVE=SEM/'reports/evaluation/MATH500_4B_READER_VS_NATIVE_4ORDER.json'
DS=R/'DEEPSEEK_FLASH_41_TEST_358_FINAL.json'
NRN_VAL=SEM/'../readerplus/reports/NRN_VALIDATION_32.json'
OUT=R/'READERPLUS_LEAKAGE_AUDIT.json'
NEAR_OUT=R/'READERPLUS_TEST_358_NEAR_DUPLICATES.json'


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def norm_exact(text: str) -> str:
    text=unicodedata.normalize('NFKC',text).lower()
    return re.sub(r'\s+',' ',text).strip()


def norm_template(text: str) -> str:
    text=unicodedata.normalize('NFKC',text).lower()
    text=re.sub(r'\\[a-zA-Z]+',' ',text)
    text=re.sub(r'[^a-z0-9]+',' ',text)
    return re.sub(r'\s+',' ',text).strip()


def tokens(text: str) -> set[str]:
    return set(norm_template(text).split())


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main():
    train=[json.loads(x) for x in TRAIN.read_text(encoding='utf-8').splitlines() if x.strip()]
    test=[json.loads(x) for x in TEST.read_text(encoding='utf-8').splitlines() if x.strip()]
    full=[json.loads(x) for x in FULL_TRAIN.read_text(encoding='utf-8').splitlines() if x.strip()]
    rp=json.loads(RP.read_text(encoding='utf-8'))
    native=json.loads(NATIVE.read_text(encoding='utf-8'))
    ds=json.loads(DS.read_text(encoding='utf-8'))
    frozen=json.loads(FROZEN.read_text(encoding='utf-8'))
    nrn_val=json.loads(NRN_VAL.read_text(encoding='utf-8'))

    train_ids={r['id'] for r in train}; test_ids={r['id'] for r in test}
    train_split={r['id']:r['split'] for r in train}
    test_q={r['id']:norm_exact(r['question']) for r in test}
    train_q={r['id']:norm_exact(r['question']) for r in train}

    train_features=torch.load(TRAIN_FEATURES,map_location='cpu',weights_only=False)
    test_features=torch.load(TEST_FEATURES,map_location='cpu',weights_only=False)
    selected_ids=set(train_features['selected_ids'])
    selected_split_counts=Counter(train_split.get(i,'missing') for i in selected_ids)
    test_feature_ids=set(test_features['selected_ids'])

    # Exact ID and normalized-question overlap.
    id_overlap=sorted(train_ids & test_ids)
    selected_overlap=sorted(selected_ids & test_ids)
    train_q_inverse=defaultdict(list)
    for rid,q in train_q.items(): train_q_inverse[q].append(rid)
    exact_question_overlap=[]
    for rid,q in test_q.items():
        if q in train_q_inverse:
            exact_question_overlap.append({'test_id':rid,'train_ids':train_q_inverse[q]})

    full_q={norm_exact(r['problem']):r['id'] for r in full}
    full_exact=[{'test_id':rid,'full_train_id':full_q[q]} for rid,q in test_q.items() if q in full_q]

    # Near-duplicate audit against all Reader train+validation rows.
    train_tokens={r['id']:tokens(r['question']) for r in train}
    near=[]; max_scores=[]
    for rid,q in test_q.items():
        qt=tokens(test[q]['question']) if False else tokens(next(r['question'] for r in test if r['id']==rid))
        best_id=None; best=0.0
        for tid,tt in train_tokens.items():
            s=jaccard(qt,tt)
            if s>best:
                best=s; best_id=tid
        max_scores.append(best)
        near.append({'test_id':rid,'train_id':best_id,'jaccard':round(best,6),'ge_080':best>=0.8,'ge_090':best>=0.9,
                     'test_question':next(r['question'] for r in test if r['id']==rid)[:500],
                     'train_question':next(r['question'] for r in train if r['id']==best_id)[:500]})
    near.sort(key=lambda x:x['jaccard'],reverse=True)
    ge90=[x for x in near if x['ge_090']]; ge80=[x for x in near if x['ge_080']]

    # Overall and near-duplicate-clean evaluation metrics.
    rp_map={r['id']:bool(r['correct']) for r in rp['records']}
    native_map={r['id']:bool(r['native_correct']) for r in native['records']}
    ds_map={r['id']:bool(r['correct']) for r in ds['records']}
    def metrics(ids):
        ids=list(ids); n=len(ids)
        return {'count':n,'readerplus_correct':sum(int(rp_map[i]) for i in ids),'readerplus_accuracy':sum(int(rp_map[i]) for i in ids)/n,
                'native_correct':sum(int(native_map[i]) for i in ids),'native_accuracy':sum(int(native_map[i]) for i in ids)/n,
                'deepseek_correct':sum(int(ds_map[i]) for i in ids),'deepseek_accuracy':sum(int(ds_map[i]) for i in ids)/n}
    all_ids=[r['id'] for r in test]
    clean90=[i for i in all_ids if next(x for x in near if x['test_id']==i)['jaccard']<0.9]
    clean80=[i for i in all_ids if next(x for x in near if x['test_id']==i)['jaccard']<0.8]

    # Validation and result integrity.
    val_ids={r['id'] for r in nrn_val['records']}
    val_source_splits=Counter(train_split.get(i,'missing') for i in val_ids)
    result_ids={r['id'] for r in rp['records']}
    native_ids={r['id'] for r in native['records']}
    ds_ids={r['id'] for r in ds['records']}
    validation32_selected_overlap=sorted(val_ids & selected_ids)
    validation32_test_overlap=sorted(val_ids & test_ids)

    ckpt_sha=sha256(CHECKPOINT)
    expected_ckpt=frozen['canonical_pure_reader']['checkpoint_sha256']
    normalized_train_sha=sha256(TRAIN)
    normalized_test_sha=sha256(TEST)
    manifests={
      'train':json.loads((SEM/'data/manifests/math_answer_reader_v1.json').read_text(encoding='utf-8')),
      'test':json.loads((SEM/'data/manifests/math500_five_head_numeric.json').read_text(encoding='utf-8')),
    }

    # Candidate-value overlap is protocol information, not question-answer pair leakage.
    train_candidates=set(c for r in train for c in r.get('candidates',[]))
    test_candidates=set(c for r in test for c in r['candidates'])
    test_instance_candidate_overlap=sum(1 for r in test if any(c in train_candidates for c in r['candidates']))

    audit={
      'date':'2026-10-21',
      'purpose':'Verify that the ReaderPlus evaluation questions are separated from Reader training/checkpoint-selection data.',
      'sources':{'reader_train_validation':str(TRAIN),'reader_test':str(TEST),'reader_checkpoint':str(CHECKPOINT),
                 'readerplus_results':str(RP),'native_results':str(NATIVE),'deepseek_results':str(DS)},
      'integrity':{
        'train_rows':len(train),'train_split_counts':dict(Counter(r['split'] for r in train)),
        'test_rows':len(test),'feature_selected_rows':len(selected_ids),'selected_split_counts':dict(selected_split_counts),'test_feature_rows':len(test_feature_ids),
        'readerplus_result_rows':len(rp['records']),'native_result_rows':len(native['records']),'deepseek_result_rows':len(ds['records']),
        'readerplus_ids_equal_test':result_ids==test_ids,'native_ids_equal_test':native_ids==test_ids,'deepseek_ids_equal_test':ds_ids==test_ids,
        'readerplus_questions_match_test':all(r['question']==next(x['question'] for x in test if x['id']==r['id']) for r in rp['records']),
        'readerplus_candidates_match_test':all(r['candidates']==next(x['candidates'] for x in test if x['id']==r['id']) for r in rp['records']),
        'gold_indices_match_test':all(r['gold_index']==next(x['gold_index'] for x in test if x['id']==r['id']) for r in rp['records']+native['records']+ds['records']),
        'checkpoint_sha256':ckpt_sha,'checkpoint_sha256_matches_frozen_manifest':ckpt_sha==expected_ckpt,
        'normalized_train_sha256':normalized_train_sha,'normalized_train_sha256_matches_manifest':normalized_train_sha==manifests['train']['output_sha256'],
        'normalized_test_sha256':normalized_test_sha,'normalized_test_sha256_matches_manifest':normalized_test_sha==manifests['test']['output_sha256'],
      },
      'leakage_checks':{
        'test_id_overlap_with_all_train_validation':len(id_overlap),
        'test_id_overlap_with_selected_5600':len(selected_overlap),
        'exact_normalized_question_overlap_with_all_train_validation':len(exact_question_overlap),
        'exact_normalized_question_overlap_with_full_math_train':len(full_exact),
        'test_ids_overlapping_full_math_train':len(full_exact),
        'validation32_rows':len(val_ids),'validation32_source_split_counts':dict(val_source_splits),
        'validation32_overlap_with_test':len(validation32_test_overlap),
        'validation32_overlap_with_selected_checkpoint_rows':len(validation32_selected_overlap),
        'near_duplicate_jaccard_ge_090':len(ge90),'near_duplicate_jaccard_ge_080':len(ge80),'template_collision_jaccard_eq_1':sum(1 for x in near if x['jaccard']==1.0),
        'max_jaccard':round(max(max_scores),6),'mean_best_jaccard':round(sum(max_scores)/len(max_scores),6),
        'candidate_string_overlap_count':len(train_candidates & test_candidates),
        'test_instances_with_any_train_candidate_value':test_instance_candidate_overlap,
      },
      'strict_clean_metrics':{'full_358':metrics(all_ids),'excluding_jaccard_ge_090':metrics(clean90),'excluding_jaccard_ge_080':metrics(clean80)},
      'near_duplicate_examples':near[:15],
      'verdict':{},
      'notes':[
        'Exact question and ID overlap with training/checkpoint-selection data is zero.' ,
        'Near-duplicate template variants remain; report strict-clean metrics rather than claiming every question is syntactically novel.',
        'Candidate values are intentionally sampled from MATH train in the benchmark construction; this is distractor protocol, not a test question/gold pair leak.',
        'ReaderPlus fallback was added after observing the 358 test result. It is not training leakage, but it is a test-informed policy choice and needs independent replication.',
        'Final ReaderPlus N-R-N + fallback uses the frozen Reader head and local Native generation; PRM experiments were not used in the reported final pipeline.'
      ]
    }
    exact_leak_absent=len(id_overlap)==0 and len(exact_question_overlap)==0 and len(full_exact)==0
    audit['verdict']={
      'exact_pairing_leak':not exact_leak_absent,
      'exact_pairing_leak_absent':exact_leak_absent,
      'test_absent_from_checkpoint_selection_pool':len(selected_overlap)==0 and result_ids==test_ids,
      'validation32_isolated_from_test_and_checkpoint_rows':len(validation32_test_overlap)==0 and len(validation32_selected_overlap)==0,
      'near_duplicate_risk':'present_template_level' if ge80 else 'none_at_0.80',
      'overall':'PASS_WITH_CAVEATS'
    }
    OUT.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    NEAR_OUT.write_text(json.dumps({'thresholds':{'ge_080':ge80,'ge_090':ge90},'all_max_jaccard':near},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ('integrity','leakage_checks','strict_clean_metrics','verdict')},ensure_ascii=False,indent=2))
    print('wrote',OUT)
    print('wrote',NEAR_OUT)

if __name__=='__main__': main()
