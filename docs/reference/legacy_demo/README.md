# HumanTwin AI: demo

**Start:** double-click `START_DEMO.bat`. The first time it needs internet for about 2 minutes. When it asks for the Colab link, paste it, or just press Enter.

The app opens on the **login page** (demo account: sara@demo.humantwin / sara-demo, or tap "Fill it in").

**The use case:** log in → the assistant builds Sara's twin (say she is allergic to sesame) → Scan a meal → confirm the foods and grams → Save to my twin → Lunch: "Suggest a lunch" → Assistant: "Can I eat tahini?" → Profile: the twin's versions.

The stage demo is still there at http://127.0.0.1:8770/ with three choices:

1. **Stage**: put it on the projector. Keys: **F** full screen, **T** timeline, **R** reset for the next group.
2. **Phone app**: scan the QR code with a phone on the same Wi-Fi.
3. **Print the cards**: Nour, Karim and Hoda, each with a QR code.

**The plate:** grilled chicken, white rice, mixed vegetables and a small cup of peanut dressing.

**Qwen2.5-VL (food photos):**
- Fast: open `Qwen_on_Colab.ipynb` in Google Colab, choose T4 GPU, Runtime > Run all, and paste the link it prints into the start window.
- Offline: install Ollama (https://ollama.com/download), run `ollama pull qwen2.5vl:3b` once, and press Enter at the link question. Slow without a GPU.
- Without either, guests tap "enter the plate by hand" and get the same results.

**If a phone cannot open the page:** allow Python through Windows Firewall (Private networks), and check both are on the same Wi-Fi.

Folders: `app` (the application), `HumanTwin_KG` (the knowledge graph). Fictional people, synthetic data. Not medical advice.
