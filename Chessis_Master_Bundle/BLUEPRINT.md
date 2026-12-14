# Chessis Master Bundle v4.0 — Final Apktool-M Verified Package
- 34 Bots (`Lm2/z;` + `Lm2/y;`): Kanya 400 TH Aggressive -> Kasimir 3300 NO Natural.
- Engines (`engines/`): `lib_sf13.so`, `lib_sf18.so`, `lib_sf19.so`, `lib_fairy.so`, `lib_fairy_rules.so`, `lib_lc0.so` with Android `noexec` auto-staging.
- Reasoning & Localized Openings (`explainer/en/`, `explainer/hi/`): `explainer_data.gz` + `opening_names.tsv` (English & Hindi).
- Vision Models (`vision/`): `chess_model_v7.tflite`, `flip_detector.tflite`, `strip_detector.tflite`, `chess_labels.txt`.
- Opening Pipeline: Curated repertoire + `CSCP` v2 binary trie + `CSEV` v1 Stockfish 18 eval cache + `LW3/e;` ply 0-1 style weights (junk sidelines like `1...Na6` blocked) + anti-repeat history + `800-1300ms` book delay.
- Middlegame/Endgame: `Lg2/j;` 12 interpolation tables + `Lg2/L;` `y[30]/z[30]` + `Lg2/p;` calibration + `Lg2/t;` 16 purpose tags + `Lg2/u;` 13 anti-blunder filters.
