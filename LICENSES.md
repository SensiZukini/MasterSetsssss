# Licences and credits

- **App source code**: MIT (see `LICENSE`). The code licence does not cover any card image.
- **CardCorpus dataset** (cards, sets, ids, relationships): CC BY 4.0, © 2026 The CardCorpus Authors. Credit: "Card data from CardCorpus (cardcorpus.com)". The fixture catalog in this repo is a subset of that data.
- **Card pictures**: © The Pokémon Company, Nintendo, Creatures, GAME FREAK, Wizards of the Coast and the illustrators. CardCorpus grants no licence to them. They are not in this repository or in any GitHub release. They exist only in the owner's locally built asset pack, for personal use on their own device.
- **PokéAPI data** (height, weight, evolution): BSD 3-Clause. Species artwork is © Nintendo/Creatures/GAME FREAK and is kept out of the repo.
- **TCGdex** (cameo data): MIT.
- **Prices**: fetched at run time from prices.cardcorpus.com (TCGplayer and Cardmarket figures) and kept on the phone until they are renewed. They are not stored in the repo or the pack.
- **SigLIP 2 base patch16-224**, used offline via ONNX Runtime to compute similarity and tags: Apache-2.0. The model weights are not bundled.
- **CardCorpus Scanner** (`github.com/cardcorpus/pokemon-card-scanner`, Apache-2.0): the app's scanner is a Swift port of it. Its models are converted to Core ML and exist only in the owner's locally built pack, under `scanner/`: the matcher (a DINOv3 ViT-S/16 fine-tune) under the DINOv3 License, which allows changes and redistribution provided its text goes along, and the others under Apache-2.0. The pack carries both licences, LICENSE.md and NOTICE ("Built with DINOv3"). The reference index (fingerprints, not pictures) is CC BY 4.0, © The CardCorpus Authors. Nothing of it is in the repo or any release; CI downloads it for one test and keeps only the log. Review: `docs/SCANNER_RESEARCH.md`.
- **Finish model** (normal, holo or reverse holo): trained for this app by `pipeline/train_finish.py` on the CardCorpus reference pictures, starting from timm's `resnet10t.c3_in1k` (Ross Wightman, Apache-2.0). Its weights exist only in the owner's pack. The public test photos used to measure it (CC BY-NC) were not trained on.
- Pokémon is a trademark of Nintendo, Creatures and GAME FREAK. This is an unofficial fan project, not affiliated with or endorsed by them.

## Folio 0.9 additions

The included species.json is a projection of the supplied reference fixture (national number, names, family and evolution links). The artwork index contains file hashes from https://github.com/PokeAPI/sprites. Optional English card data comes from https://github.com/PokemonTCG/pokemon-tcg-data and reference pictures from https://images.scrydex.com. These external resources remain subject to their respective owners' terms. No card pictures or Pokémon artwork are included. The embedded subset font uses Noto Sans JP under the SIL Open Font License (OFL.txt). The Windows package includes the official CPython embeddable runtime and wheel licenses in runtime.
