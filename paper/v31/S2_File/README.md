# Reproducing the paired comparisons

Min Huang and Mingyan Liu · Candidate answers change the value of reusing unfinished mathematical drafts in a language model

The 198 rows in paired.csv are sorted by question identifier. Values encode correct (1) and all other outcomes (0). The primary columns both, draft, candidates and question correspond to both inputs, only a draft, only candidates and neither. The remaining columns full, beginning, end and empty refer to the four retention requests with candidates. These come from the separate retention records.

## From this supplement

In this directory, use Python 3.14.6 with SciPy 1.16.3 and NumPy 2.3.5. Pick an output directory that does not yet exist.

    python -m pip install scipy==1.16.3 numpy==2.3.5
    python reproduce_v31.py check

Compare the CSV files in check with expected. Tiny floating-point differences may occur across implementations. Table 1 includes two descriptive rows with blank test fields. Table 2 rows give the draft effect without candidates and columns give the draft effect with candidates. The interaction is the latter effect minus the former. Table 3 uses a separate six-comparison Holm adjustment. Only outcomes within each study are paired.

## From original records

The GitHub data revision is 07878f830d43f29551d5fa4f3ae0a1dc6f5f5845. Run the following from the supplement directory. The code checks the regenerated 198 rows against paired.csv before producing estimates.

    git clone https://github.com/Skywalkerhm/large-language-model-mathematical-performance.git archive
    git -C archive checkout --detach 07878f830d43f29551d5fa4f3ae0a1dc6f5f5845
    python reproduce_v31.py from_records archive

Tables 1–2 and the interaction read results/readerplus/study_recovery_confirm_v1/development/primary_runs.jsonl. Table 3 reads results/readerplus/study_retention_full_v1/raw/completion_runs.jsonl. S1 Sections A–G describe the selection, scoring and additional comparisons. For an independent offline rescore, follow docs/REPRODUCE.md in the archive. See docs/PAPER_TABLE_MAP.md there for the additional analyses. No inference or API key is required.
