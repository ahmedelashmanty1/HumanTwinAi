# Salt in the catalogue's recipes

Written by `python -m app.catalogue.salt report` from `data/catalogue/salt_plan.csv`, `salt_basis.csv` and `meals.yaml`. The method is in `services/api/app/catalogue/salt.py`.

**These are estimates and no person has reviewed them.** The measured dishes are Lebanese, one sample per region, and differ up to about four times between regions. No laboratory values for Egyptian dishes were found. Most USDA "with salt" values are calculated with a fixed rate, not measured.

## Amount per meal

Sodium is for the whole meal. The daily level in the safety check is 2,300 mg.

| Meal | Salt added | Sodium before | Sodium now | Basis |
|---|---|---|---|---|
| Chicken salad with peanut dressing | 0.0 g | 116 mg | 116 mg | no salt added |
| Chicken, rice and vegetables | 3.1 g | 143 mg | 1,344 mg | usda_rice, usda_mixed_veg, usda_rate |
| Chicken, lentils and vegetables | 2.6 g | 144 mg | 1,152 mg | usda_lentils, usda_mixed_veg, usda_rate |
| Eggs, bread and salad | 1.3 g | 469 mg | 973 mg | fattoush, usda_rate |
| Koshari | 3.2 g | 18 mg | 1,258 mg | usda_rice, usda_pasta, usda_lentils, usda_chickpeas, usda_tomato_sauce |
| Ful medames with bread | 2.8 g | 265 mg | 1,350 mg | ful |
| Ta'meya sandwich | 0.8 g | 537 mg | 847 mg | falafel |
| Molokhia with chicken and rice | 4.7 g | 113 mg | 1,935 mg | molokhia, usda_rice |
| Mahshi kousa (stuffed zucchini) | 4.1 g | 16 mg | 1,605 mg | kousa_mahshi |
| Fatta with beef | 2.8 g | 292 mg | 1,377 mg | usda_rice, usda_tomato_sauce, usda_rate |
| Bessara with bread | 1.4 g | 269 mg | 812 mg | usda_fava, usda_jute |
| Egyptian breakfast plate | 1.5 g | 780 mg | 1,361 mg | ful |
| Shakshuka with bread | 2.2 g | 437 mg | 1,290 mg | usda_rate |
| Sayadeya (fish with rice) | 3.8 g | 88 mg | 1,561 mg | sayadeya |
| Kofta with rice and salad | 3.6 g | 103 mg | 1,499 mg | kofta, usda_rice, fattoush |
| Lentil soup with bread | 1.6 g | 196 mg | 816 mg | usda_lentils, usda_rate |
| Roz bel laban (rice pudding) | 0.0 g | 87 mg | 87 mg | no salt added |
| Salata baladi | 1.8 g | 11 mg | 709 mg | fattoush |
| Baba ghanoug with bread | 1.6 g | 278 mg | 898 mg | baba_ghanoug |
| Hawawshi | 1.4 g | 460 mg | 1,002 mg | kofta |
| Mesaqa'a (eggplant in tomato sauce) with rice | 5.5 g | 16 mg | 2,148 mg | moussaka, usda_rice |
| Bamya (okra stew) with rice | 4.9 g | 77 mg | 1,976 mg | bamya, usda_rice |
| White cheese and tomato sandwich | 0.0 g | 910 mg | 910 mg | no salt added |
| Ful and egg sandwich | 1.3 g | 404 mg | 908 mg | ful |
| Chicken shawarma plate | 1.6 g | 391 mg | 1,011 mg | shawarma_chicken |
| Kebda eskandarani (Alexandrian liver) sandwich | 0.9 g | 417 mg | 766 mg | usda_rate |
| Hummus plate with bread and vegetables | 0.2 g | 498 mg | 576 mg | hummus |
| Oatmeal with milk and banana | 0.0 g | 90 mg | 90 mg | no salt added |
| Yogurt with apple and almonds | 0.0 g | 80 mg | 80 mg | no salt added |
| Tuna salad | 2.1 g | 77 mg | 891 mg | usda_tuna, fattoush |
| Grilled chicken with baked potato and salad | 2.6 g | 143 mg | 1,150 mg | fattoush, usda_rate |
| Beef and vegetable stew with rice | 4.1 g | 142 mg | 1,731 mg | usda_rice, usda_tomato_sauce, usda_rate |
| Pasta with tomato sauce and parmesan | 2.1 g | 287 mg | 1,100 mg | usda_pasta, usda_tomato_sauce |
| Vegetable omelette with bread | 1.3 g | 463 mg | 967 mg | usda_rate |
| Fruit plate | 0.0 g | 2 mg | 2 mg | no salt added |
| Peanut butter toast with banana | 0.0 g | 277 mg | 277 mg | no salt added |
| Rice with vegetables and yogurt | 2.4 g | 100 mg | 1,030 mg | usda_rice, usda_mixed_veg |
| Garlic shrimp with rice | 2.2 g | 137 mg | 989 mg | usda_rice, usda_rate |
| Salmon with vegetables | 1.8 g | 144 mg | 842 mg | usda_mixed_veg, usda_rate |

## Where the levels come from

| Basis | Sodium per 100 g | Range | Source |
|---|---|---|---|
| ful | 494.4 mg | 272 to 960 | Foul moudamas: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| falafel | 620 mg | 520 to 760 | Falafel: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| molokhia | 405.6 mg | 280 to 668 | Yakhnet mloukhie: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| kousa_mahshi | 460.8 mg | 280 to 704 | Koussa mihchi: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| sayadeya | 460 mg | 320 to 600 | Sayadieh: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| baba_ghanoug | 346.4 mg | 252 to 480 | Baba ghanouj: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| moussaka | 451.2 mg | 240 to 760 | Mousaka batinjen: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| bamya | 400 mg | 280 to 600 | Yakhnet bemieh: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| hummus | 328 mg | 240 to 400 | Hummus bi tahini: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| shawarma_chicken | 444.8 mg | 320 to 560 | Shawarma djeij: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| kofta | 428 mg | 320 to 500 | Kafta w batata, nearest measured dish: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| fattoush | 292 mg | 120 to 520 | Fattoush, nearest measured salad: mean of 5 samples, one per Lebanese governorate (chloride titration). https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7702163/ |
| usda_rice | 382 mg | not given | White rice, cooked, with salt; SR28 20545, 1 data point. https://fdc.nal.usda.gov/ |
| usda_pasta | 131 mg | not given | Pasta, cooked, with added salt; SR28 20521, mean of 5 data points. https://fdc.nal.usda.gov/ |
| usda_lentils | 238 mg | not given | Lentils, cooked, with salt; SR28 16370, calculated by USDA. https://fdc.nal.usda.gov/ |
| usda_chickpeas | 243 mg | not given | Chickpeas, cooked, with salt; SR28 16357, calculated by USDA. https://fdc.nal.usda.gov/ |
| usda_fava | 241 mg | not given | Broad beans, cooked, with salt; SR28 16353, calculated by USDA. https://fdc.nal.usda.gov/ |
| usda_jute | 247 mg | not given | Jute leaves, cooked, with salt; SR28 11789, calculated by USDA. https://fdc.nal.usda.gov/ |
| usda_mixed_veg | 271 mg | not given | Mixed vegetables, cooked, with salt; SR28 11894, calculated by USDA. https://fdc.nal.usda.gov/ |
| usda_tomato_sauce | 474 mg | not given | Tomato sauce, canned (regular); SR28 11549, mean of 12 data points. https://fdc.nal.usda.gov/ |
| usda_tuna | 247 mg | not given | Tuna, canned in water, drained (regular); SR28 15121, mean of 24 data points. https://fdc.nal.usda.gov/ |
| usda_rate | +236 mg | not given | USDA adds 236 mg of sodium (0.6 g of salt) per 100 g in its calculated "with salt" records; used here for foods with no such record. https://fdc.nal.usda.gov/ |
