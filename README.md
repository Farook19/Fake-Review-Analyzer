# TruthLens — Fake Review Detection System
### Major Project | Course: B22CI0605 | 6th Semester

---

## Project Overview
TruthLens is an AI-powered Fake Review Detection System that analyzes product/service reviews
and classifies them as FAKE, SUSPECT, or REAL using rule-based NLP and linguistic forensics.

---

## Features
- Single review deep analysis with 8 scoring dimensions
- Batch analysis for up to 10 reviews with duplicate detection
- Side-by-side review comparison via `/api/compare`
- Live session analytics dashboard (real-time, not hardcoded)
- Shareable report links
- Export results as JSON or CSV
- Session history tracking
- Light / Dark theme toggle
- Responsive design for all screen sizes
- Sample reviews to demonstrate detection

---

## Detection Engine — 8 Scoring Dimensions

| Dimension              | Weight | Description |
|------------------------|--------|-------------|
| Linguistic Analysis    | 28%    | Exclamation marks, ALL CAPS, spam keywords, repetition |
| Specificity Scoring    | 22%    | Detail richness, product features, timeframes |
| Sentiment Mismatch     | 18%    | Positive/negative words vs. star rating |
| Spam Indicators        | 10%    | Punctuation density, CTA phrases, URLs |
| Reviewer Pattern       | 8%     | Auto-generated name detection |
| Emoji Spam             | 5%     | Excessive or repeated emoji usage |
| Readability (FK)       | 4%     | Flesch-Kincaid — flags unnaturally simple or complex text |
| Template Detection     | 3%     | Fill-in-the-blank fake review pattern matching |
| Length Anomaly         | 2%     | Suspiciously short or padded reviews |

**Verdict Thresholds:**
- Fake Score ≥ 62 → **FAKE**
- Fake Score 40–61 → **SUSPECT**
- Fake Score < 40 → **REAL**

**Passive Signals (non-weighted):**
- Time-of-day anomaly: reviews submitted between UTC 1–5 AM flagged as possible bot activity (+5 to fake score)
- Near-duplicate detection in batch: Jaccard similarity > 80% triggers a red flag

---

## Setup & Run

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the application
```bash
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

---

## Project Structure
```
fake_review_detector/
├── app.py              ← Flask backend + detection engine
├── requirements.txt    ← Python dependencies
├── README.md
└── templates/
    └── index.html      ← Full frontend (HTML + CSS + JS)
```

---

## API Endpoints

| Endpoint              | Method | Description |
|-----------------------|--------|-------------|
| `/`                   | GET    | Main web interface |
| `/api/analyze`        | POST   | Analyze single review |
| `/api/batch`          | POST   | Batch analyze up to 10 reviews |
| `/api/compare`        | POST   | Side-by-side comparison of two reviews |
| `/api/stats`          | GET    | Live session statistics |
| `/api/share`          | POST   | Generate shareable report link |
| `/api/export/<fmt>`   | POST   | Export results as `json` or `csv` |
| `/report/<id>`        | GET    | View a shared report |

---

### `/api/analyze` Request Body
```json
{
  "review": "This product is AMAZING!!! BUY NOW!!!",
  "product": "Bluetooth Speaker",
  "rating": "5",
  "reviewer": "User2847x"
}
```

### `/api/analyze` Response
```json
{
  "verdict": "FAKE",
  "fakeScore": 78,
  "confidence": 78,
  "linguisticScore": 85,
  "sentimentScore": 40,
  "specificityScore": 12,
  "spamScore": 72,
  "reviewerScore": 55,
  "emojiScore": 0,
  "readabilityScore": 18,
  "templateScore": 25,
  "lengthScore": 20,
  "timeAnomaly": false,
  "predictedRating": 5,
  "detectedLanguage": "English",
  "redFlags": ["Excessive exclamation marks", "ALL CAPS detected", "CTA language found"],
  "greenFlags": [],
  "wordCount": 7,
  "sentenceCount": 1,
  "summary": "High probability fake review (78% confidence) due to spam patterns and unnatural language.",
  "timestamp": "2024-01-15 14:23:11"
}
```

---

### `/api/compare` Request Body
```json
{
  "review1": { "review": "Amazing product!!!", "rating": "5" },
  "review2": { "review": "Used it for 2 weeks. Battery lasts long but build feels cheap.", "rating": "3" }
}
```

### `/api/compare` Response
```json
{
  "review1": { "verdict": "FAKE", "fakeScore": 74, "..." : "..." },
  "review2": { "verdict": "REAL", "fakeScore": 28, "...": "..." },
  "diff": {
    "fakeScoreDiff": -46,
    "linguisticDiff": -30,
    "spamDiff": -20,
    "specificityDiff": 40,
    "morelikelyFake": "review1"
  }
}
```

---

### `/api/batch` — Duplicate Detection
Each result includes a `duplicateOf` field (index of the similar review, or `null`).
Batch summary includes a `duplicates` count.

---

## Technologies Used
- **Backend:** Python 3, Flask
- **NLP:** Rule-based pattern matching, Regex, Sentiment lexicons, Flesch-Kincaid readability
- **Frontend:** HTML5, CSS3 (CSS Variables, Grid, Flexbox), Vanilla JavaScript
- **Fonts:** Space Grotesk, JetBrains Mono

---

## Team
- Course: B22CI0605 — Major Project (6th Semester)
- Domain: Artificial Intelligence & Natural Language Processing
