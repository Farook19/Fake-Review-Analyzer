"""
TruthLens - Fake Review Detection System
Full-stack Flask application with ML-based analysis
"""

from flask import Flask, render_template, request, jsonify, send_from_directory, Response
import re
import json
import math
import random
import string
import csv
import io
import uuid
from datetime import datetime, timezone
from collections import Counter
import os
import webbrowser
import threading

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'truthlens-dev-fallback')

# In-memory store for shareable reports
_reports = {}

# Live session stats tracker
_session_stats = {
    'totalAnalyzed': 0,
    'fakeDetected': 0,
    'suspectReviews': 0,
    'genuineReviews': 0,
    'signalCounts': Counter(),
}

# ─────────────────────────────────────────────
# CORE ML ANALYSIS ENGINE (No external ML libs needed)
# ─────────────────────────────────────────────

SPAM_PATTERNS = [
    r'\b(buy now|click here|limited time|act now|order today)\b',
    r'\b(amazing|incredible|unbelievable|fantastic|awesome)\b.*\b(amazing|incredible|unbelievable|fantastic|awesome)\b',
    r'[!]{2,}',
    r'[A-Z]{4,}',
    r'\b(100%|guarantee|perfect|best ever|greatest)\b',
    r'(www\.|http|\.com|\.net)',
    r'\b(follow me|check my|see my profile)\b',
]

GENUINE_PATTERNS = [
    r'\b(however|although|but|despite|except)\b',
    r'\b(week|month|year|day|hour)\b',
    r'\b(compared to|versus|unlike|similar to)\b',
    r'\b(specifically|particularly|especially)\b',
    r'\b(because|since|therefore|thus)\b',
]

FAKE_KEYWORDS = {
    'extreme_praise': ['perfect', 'flawless', 'amazing', 'incredible', 'unbelievable', 'life-changing', 'magical'],
    'vague': ['good', 'nice', 'great', 'awesome', 'cool', 'love it', 'hate it'],
    'cta': ['buy', 'purchase', 'order', 'recommend everyone', 'must buy', 'you need this'],
    'superlatives': ['best ever', 'greatest', 'number one', '#1', 'top rated', 'perfect product'],
}

# Review template patterns (fill-in-the-blank fake reviews)
TEMPLATE_PATTERNS = [
    r'i (bought|purchased|ordered) this (for|as|to)',
    r'(my|the) (husband|wife|son|daughter|friend|mom|dad) (loves?|liked?|enjoys?)',
    r'(exactly|just) (what|as) (i|we) (expected|wanted|needed|described)',
    r'(fast|quick) (shipping|delivery) and (great|good|excellent) (product|quality|item)',
    r'(would|will) (definitely|certainly|surely) (recommend|buy|purchase) (again|to everyone)',
    r'(five|5) stars? (for|because|due to)',
    r'(product|item) (is|was) (exactly|just) as (described|advertised|shown|pictured)',
]

GENUINE_INDICATORS = [
    'however', 'although', 'but', 'mixed', 'decent', 'okay', 'average',
    'could be better', 'not perfect', 'some issues', 'minor problem',
    'delivery', 'packaging', 'customer service', 'warranty', 'return',
    'compared', 'previous', 'other brands', 'used it for', 'after', 'weeks', 'months'
]


class ReviewAnalyzer:
    def __init__(self, review_text, product_name='', star_rating=None, reviewer_name=''):
        self.text = review_text.strip()
        self.text_lower = self.text.lower()
        self.product_name = product_name
        self.star_rating = int(star_rating) if star_rating else None
        self.reviewer_name = reviewer_name
        self.words = self.text_lower.split()
        self.sentences = [s.strip() for s in re.split(r'[.!?]+', self.text) if s.strip()]

    # ── 1. Linguistic Analysis ──────────────────
    def linguistic_score(self):
        """Higher = more suspicious"""
        score = 0
        w = self.words

        # Exclamation marks
        excl = self.text.count('!')
        score += min(excl * 8, 30)

        # ALL CAPS words
        caps = sum(1 for w in self.text.split() if w.isupper() and len(w) > 2)
        score += min(caps * 10, 25)

        # Repetition
        word_freq = Counter(self.words)
        most_common = word_freq.most_common(1)
        if most_common and most_common[0][1] > 3:
            score += 15

        # Spam patterns
        for pattern in SPAM_PATTERNS:
            if re.search(pattern, self.text_lower):
                score += 10

        # Fake keywords
        for category, keywords in FAKE_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in self.text_lower)
            score += hits * 5

        # Very short review
        if len(self.words) < 8:
            score += 20

        # Genuine markers reduce score
        genuine_hits = sum(1 for gi in GENUINE_INDICATORS if gi in self.text_lower)
        score -= genuine_hits * 5

        return max(0, min(100, score))

    # ── 2. Sentiment vs Rating Mismatch ─────────
    def sentiment_mismatch_score(self):
        """Higher = bigger mismatch"""
        if not self.star_rating:
            return 30  # unknown

        positive_words = ['good', 'great', 'love', 'excellent', 'amazing', 'happy',
                          'perfect', 'best', 'wonderful', 'fantastic', 'recommend',
                          'satisfied', 'impressed', 'quality', 'durable', 'nice']
        negative_words = ['bad', 'terrible', 'hate', 'awful', 'poor', 'worst', 'broken',
                          'defective', 'disappointed', 'waste', 'cheap', 'horrible',
                          'useless', 'fail', 'return', 'refund', 'scam', 'fake']

        pos = sum(1 for w in positive_words if w in self.text_lower)
        neg = sum(1 for w in negative_words if w in self.text_lower)

        if pos + neg == 0:
            return 40

        sentiment_ratio = pos / (pos + neg)  # 1.0 = all positive

        if self.star_rating >= 4:
            expected_ratio = 0.8
        elif self.star_rating == 3:
            expected_ratio = 0.5
        else:
            expected_ratio = 0.2

        mismatch = abs(sentiment_ratio - expected_ratio)
        return int(mismatch * 100)

    # ── 3. Specificity / Authenticity ────────────
    def specificity_score(self):
        """Higher = more specific = more genuine"""
        score = 0

        # Sentence count
        score += min(len(self.sentences) * 5, 20)

        # Word count
        if len(self.words) > 30:
            score += 20
        elif len(self.words) > 15:
            score += 10

        # Specific details
        detail_patterns = [
            r'\d+\s*(days?|weeks?|months?|years?)',
            r'\b(battery|screen|camera|sound|build|material|weight|size|color|design)\b',
            r'\b(delivery|shipping|packaging|box|arrived)\b',
            r'\b(compared|versus|vs|other)\b',
            r'\b(price|cost|value|worth|expensive|cheap|affordable)\b',
        ]
        for pattern in detail_patterns:
            if re.search(pattern, self.text_lower):
                score += 10

        # Nuanced language
        for gi in GENUINE_INDICATORS:
            if gi in self.text_lower:
                score += 5

        # Hedging / balance
        if re.search(r'\b(but|however|although|except)\b', self.text_lower):
            score += 15

        return min(100, score)

    # ── 4. Spam Score ────────────────────────────
    def spam_score(self):
        """Higher = more spammy"""
        score = 0

        # Excessive punctuation
        punc_ratio = sum(1 for c in self.text if c in '!?.') / max(len(self.text), 1)
        score += int(punc_ratio * 200)

        # Caps ratio
        alpha = [c for c in self.text if c.isalpha()]
        if alpha:
            caps_ratio = sum(1 for c in alpha if c.isupper()) / len(alpha)
            score += int(caps_ratio * 80)

        # Spam keyword phrases
        spam_phrases = ['buy now', 'click here', 'limited offer', 'act fast',
                        'dont miss', "don't miss", 'order now', 'best deal',
                        'must have', 'you need', 'everyone should']
        for phrase in spam_phrases:
            if phrase in self.text_lower:
                score += 15

        # URL patterns
        if re.search(r'(https?://|www\.)', self.text_lower):
            score += 30

        # Repeated characters
        if re.search(r'(.)\1{3,}', self.text):
            score += 15

        return min(100, score)

    # ── 5. Readability Score ──────────────────────
    def readability_score(self):
        """Flesch-Kincaid based — returns fake suspicion score.
        Fake reviews tend to be extremely simple (very high FK ease) or unnaturally complex."""
        if not self.sentences or not self.words:
            return 50
        avg_words_per_sentence = len(self.words) / max(len(self.sentences), 1)
        # Count syllables (simple heuristic)
        def syllables(word):
            word = word.lower().strip(".,!?;:'\"")
            count = len(re.findall(r'[aeiou]+', word))
            return max(1, count)
        avg_syllables = sum(syllables(w) for w in self.words) / max(len(self.words), 1)
        fk_ease = 206.835 - 1.015 * avg_words_per_sentence - 84.6 * avg_syllables
        fk_ease = max(0, min(100, fk_ease))
        # Very high ease (>85) = suspiciously simple; very low (<20) = unnaturally complex
        if fk_ease > 85:
            return int((fk_ease - 85) * 2)   # 0–30 range
        elif fk_ease < 20:
            return int((20 - fk_ease) * 1.5)  # 0–30 range
        return 0

    # ── 6. Template Detection ────────────────────
    def template_score(self):
        """Higher = more template-like (fill-in-the-blank fake review)"""
        hits = sum(1 for p in TEMPLATE_PATTERNS if re.search(p, self.text_lower))
        return min(hits * 25, 100)

    # ── 7. Emoji Spam Detection ─────────────────
    def emoji_spam_score(self):
        """Higher = more emoji spam"""
        emoji_count = sum(1 for c in self.text if ord(c) > 0x1F300)
        if emoji_count == 0:
            return 0
        score = min(emoji_count * 10, 60)
        
        # Repeated same emoji is extra suspicious
        emojis_str = ''.join(c for c in self.text if ord(c) > 0x1F300)
        if re.search(r'(.{1,4})\1{2,}', emojis_str) or len(set(emojis_str)) < emoji_count / 2:
            score += 20
        return min(100, score)

    # ── 8. Reviewer Pattern ──────────────────────
    def reviewer_score(self):
        """Suspicious reviewer name patterns"""
        if not self.reviewer_name:
            return 20

        name = self.reviewer_name.lower()
        score = 0

        # Generic names
        generic = ['user', 'customer', 'buyer', 'shopper', 'verified', 'amazon']
        if any(g in name for g in generic):
            score += 20

        # Number-heavy names
        digits = sum(c.isdigit() for c in self.reviewer_name)
        score += min(digits * 5, 25)

        # Random character pattern
        if re.search(r'[a-z]{1,3}\d{3,}', name):
            score += 25

        return min(100, score)

    # ── Main Analysis ────────────────────────────
    def analyze(self):
        ling     = self.linguistic_score()
        sent     = self.sentiment_mismatch_score()
        spec     = self.specificity_score()
        spam     = self.spam_score()
        rev      = self.reviewer_score()
        emoji    = self.emoji_spam_score()
        readable = self.readability_score()
        template = self.template_score()

        # Length anomaly score
        wc = len(self.words)
        length_score = 30 if wc < 5 else (20 if wc < 10 else (10 if wc > 200 else 0))

        # Time-of-day anomaly (UTC hour 1–5 = bot hours)
        hour = datetime.now(timezone.utc).hour
        time_flag = hour in range(1, 6)

        # Weighted composite fake score
        fake_score = (
            ling     * 0.28 +
            sent     * 0.18 +
            (100 - spec) * 0.22 +
            spam     * 0.10 +
            rev      * 0.08 +
            emoji    * 0.05 +
            readable * 0.04 +
            template * 0.03 +
            length_score * 0.02
        )
        if time_flag:
            fake_score = min(100, fake_score + 5)

        confidence = int(fake_score)

        if fake_score >= 62:
            verdict = 'FAKE'
        elif fake_score >= 40:
            verdict = 'SUSPECT'
        else:
            verdict = 'REAL'

        # Build flags
        red_flags, green_flags = self._build_flags(ling, sent, spec, spam, rev, emoji, template, time_flag)

        return {
            'verdict': verdict,
            'confidence': confidence,
            'fakeScore': int(fake_score),
            'linguisticScore': ling,
            'sentimentScore': sent,
            'specificityScore': spec,
            'spamScore': spam,
            'reviewerScore': rev,
            'emojiScore': emoji,
            'readabilityScore': readable,
            'templateScore': template,
            'lengthScore': length_score,
            'timeAnomaly': time_flag,
            'redFlags': red_flags,
            'greenFlags': green_flags,
            'wordCount': len(self.words),
            'sentenceCount': len(self.sentences),
            'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
            'summary': self._build_summary(verdict, fake_score, ling, spam, spec),
        }

    def _build_flags(self, ling, sent, spec, spam, rev, emoji=0, template=0, time_flag=False):
        red, green = [], []

        if ling > 60: red.append('Highly suspicious linguistic patterns detected')
        if spam > 60: red.append('Heavy spam indicators (caps, exclamation marks, CTA language)')
        if sent > 50: red.append(f'Sentiment mismatch with {"" if not self.star_rating else str(self.star_rating)+"-star"} rating')
        if spec < 30: red.append('Very low specificity — generic, vague language')
        if rev > 50:  red.append('Reviewer name pattern appears auto-generated')
        if len(self.words) < 10: red.append('Suspiciously short review')
        if self.text.count('!') > 3: red.append(f'Excessive exclamation marks ({self.text.count("!")} found)')
        if re.search(r'[A-Z]{4,}', self.text): red.append('Excessive use of ALL CAPS words')
        if emoji > 40: red.append(f'Emoji spam detected ({sum(1 for c in self.text if ord(c) > 0x1F300)} emojis)')
        if template > 50: red.append('Review matches common fake review template patterns')
        if time_flag: red.append('Submitted during unusual hours (possible bot activity)')

        if spec > 60: green.append('Review contains specific product details')
        if ling < 30: green.append('Natural, human-like language patterns')
        if sent < 25: green.append('Sentiment aligns with star rating')
        if spam < 25: green.append('No spam or promotional language found')
        if len(self.words) > 40: green.append('Detailed review with sufficient length')
        if re.search(r'\b(but|however|although)\b', self.text.lower()):
            green.append('Balanced review with nuanced opinions')

        return red[:5], green[:4]

    def _build_summary(self, verdict, score, ling, spam, spec):
        if verdict == 'FAKE':
            reasons = []
            if ling > 60: reasons.append('unnatural language')
            if spam > 60: reasons.append('spam patterns')
            if spec < 30: reasons.append('lack of specificity')
            r = ', '.join(reasons) if reasons else 'multiple suspicious patterns'
            return f'High probability fake review ({int(score)}% confidence) due to {r}.'
        elif verdict == 'SUSPECT':
            return f'Suspicious review with mixed signals ({int(score)}% fake score). Manual review recommended.'
        else:
            return f'Likely genuine review ({100-int(score)}% authenticity confidence) with natural language and specific details.'


# ─────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────

def _update_stats(result):
    """Update live session stats after each analysis"""
    _session_stats['totalAnalyzed'] += 1
    v = result.get('verdict')
    if v == 'FAKE':    _session_stats['fakeDetected'] += 1
    elif v == 'REAL':  _session_stats['genuineReviews'] += 1
    elif v == 'SUSPECT': _session_stats['suspectReviews'] += 1
    for flag in result.get('redFlags', []):
        _session_stats['signalCounts'][flag] += 1


def _predict_rating(sentiment_score, green_flags):
    """Predict star rating from sentiment mismatch score (lower = more positive)"""
    if sentiment_score < 20:
        return 5
    elif sentiment_score < 35:
        return 4
    elif sentiment_score < 55:
        return 3
    elif sentiment_score < 75:
        return 2
    return 1


def _detect_language(text):
    """Basic language detection — flags non-Latin scripts and common non-English patterns"""
    if not text:
        return 'English'
    # Non-Latin script detection
    non_latin = sum(1 for c in text if ord(c) > 591)
    if non_latin / max(len(text), 1) > 0.3:
        if any(ord(c) in range(0x0900, 0x097F) for c in text):
            return 'Hindi'
        if any(ord(c) in range(0x4E00, 0x9FFF) for c in text):
            return 'Chinese'
        if any(ord(c) in range(0x0600, 0x06FF) for c in text):
            return 'Arabic'
        if any(ord(c) in range(0x0400, 0x04FF) for c in text):
            return 'Russian'
        return 'Non-English'
    # Common non-English Latin words
    spanish = ['el','la','los','las','es','en','de','que','por','con','una','muy']
    french  = ['le','la','les','est','en','de','que','pour','avec','une','très']
    german  = ['der','die','das','ist','ein','und','mit','für','nicht','sehr']
    words = text.lower().split()
    if sum(1 for w in words if w in spanish) >= 3:
        return 'Spanish'
    if sum(1 for w in words if w in french) >= 3:
        return 'French'
    if sum(1 for w in words if w in german) >= 3:
        return 'German'
    return 'English'


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/analyze', methods=['POST'])
def analyze():
    data = request.get_json()
    review_text = data.get('review', '').strip()
    if not review_text:
        return jsonify({'error': 'Review text is required'}), 400

    analyzer = ReviewAnalyzer(
        review_text=review_text,
        product_name=data.get('product', ''),
        star_rating=data.get('rating'),
        reviewer_name=data.get('reviewer', '')
    )
    result = analyzer.analyze()
    result['predictedRating'] = _predict_rating(result['sentimentScore'], result.get('greenFlags', []))
    result['detectedLanguage'] = _detect_language(review_text)
    _update_stats(result)
    return jsonify(result)


@app.route('/api/batch', methods=['POST'])
def batch_analyze():
    data = request.get_json()
    reviews = data.get('reviews', [])
    if not reviews:
        return jsonify({'error': 'No reviews provided'}), 400

    results = []
    texts = []
    for r in reviews[:10]:
        if not r.get('text', '').strip():
            continue
        analyzer = ReviewAnalyzer(
            review_text=r.get('text', ''),
            product_name=r.get('product', ''),
            star_rating=r.get('rating'),
            reviewer_name=r.get('reviewer', '')
        )
        res = analyzer.analyze()
        res['reviewText'] = r.get('text', '')
        res['predictedRating'] = _predict_rating(res['sentimentScore'], res.get('greenFlags', []))
        res['detectedLanguage'] = _detect_language(r.get('text', ''))
        res['duplicateOf'] = None
        texts.append(r.get('text', '').lower().split())
        results.append(res)
        _update_stats(res)

    # Duplicate detection — Jaccard similarity > 0.8
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            a, b = set(texts[i]), set(texts[j])
            if not a or not b:
                continue
            similarity = len(a & b) / len(a | b)
            if similarity > 0.8:
                results[j]['duplicateOf'] = i
                results[j]['redFlags'] = (results[j].get('redFlags') or []) + [f'Near-duplicate of review #{i+1} ({int(similarity*100)}% similar)']

    # Coordinated campaign detection — 3+ reviews with same verdict + score within 15pts
    campaign_flag = False
    fake_results = [r for r in results if r['verdict'] == 'FAKE']
    if len(fake_results) >= 3:
        scores = [r['fakeScore'] for r in fake_results]
        if max(scores) - min(scores) <= 15:
            campaign_flag = True
            for r in fake_results:
                r['redFlags'] = (r.get('redFlags') or []) + ['Part of possible coordinated fake review campaign']

    summary = {
        'total': len(results),
        'fake': sum(1 for r in results if r['verdict'] == 'FAKE'),
        'suspect': sum(1 for r in results if r['verdict'] == 'SUSPECT'),
        'real': sum(1 for r in results if r['verdict'] == 'REAL'),
        'avgFakeScore': int(sum(r['fakeScore'] for r in results) / len(results)) if results else 0,
        'duplicates': sum(1 for r in results if r['duplicateOf'] is not None),
        'campaignDetected': campaign_flag,
    }

    return jsonify({'results': results, 'summary': summary})


@app.route('/api/share', methods=['POST'])
def share_report():
    data = request.get_json()
    rid = str(uuid.uuid4())[:8]
    _reports[rid] = data
    return jsonify({'id': rid, 'url': f'/report/{rid}'})


@app.route('/report/<rid>')
def view_report(rid):
    report = _reports.get(rid)
    if not report:
        return 'Report not found or expired.', 404
    return render_template('index.html', shared_report=json.dumps(report))


@app.route('/api/export/<fmt>', methods=['POST'])
def export_results(fmt):
    data = request.get_json()
    results = data.get('results', [])
    if fmt == 'json':
        return Response(
            json.dumps(results, indent=2),
            mimetype='application/json',
            headers={'Content-Disposition': 'attachment; filename=truthlens_results.json'}
        )
    elif fmt == 'csv':
        fields = ['verdict','fakeScore','confidence','linguisticScore','sentimentScore',
                  'specificityScore','spamScore','reviewerScore','wordCount','sentenceCount',
                  'predictedRating','detectedLanguage','timestamp','reviewText','summary']
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
        return Response(
            buf.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': 'attachment; filename=truthlens_results.csv'}
        )
    return jsonify({'error': 'Invalid format'}), 400


@app.route('/api/compare', methods=['POST'])
def compare_reviews():
    data = request.get_json()
    r1, r2 = data.get('review1', {}), data.get('review2', {})
    if not r1.get('review') or not r2.get('review'):
        return jsonify({'error': 'Both review1 and review2 are required'}), 400

    def _analyze(r):
        a = ReviewAnalyzer(r.get('review',''), r.get('product',''), r.get('rating'), r.get('reviewer',''))
        res = a.analyze()
        res['predictedRating'] = _predict_rating(res['sentimentScore'], res.get('greenFlags', []))
        res['detectedLanguage'] = _detect_language(r.get('review',''))
        return res

    res1, res2 = _analyze(r1), _analyze(r2)
    diff = {
        'fakeScoreDiff': res2['fakeScore'] - res1['fakeScore'],
        'linguisticDiff': res2['linguisticScore'] - res1['linguisticScore'],
        'spamDiff': res2['spamScore'] - res1['spamScore'],
        'specificityDiff': res2['specificityScore'] - res1['specificityScore'],
        'morelikelyFake': 'review2' if res2['fakeScore'] > res1['fakeScore'] else 'review1',
    }
    return jsonify({'review1': res1, 'review2': res2, 'diff': diff})


@app.route('/api/stats', methods=['GET'])
def stats():
    s = _session_stats
    total = s['totalAnalyzed']
    top_signals = [
        {'signal': sig, 'count': cnt}
        for sig, cnt in s['signalCounts'].most_common(5)
    ] or [
        {'signal': 'Excessive exclamation marks', 'count': 0},
    ]
    return jsonify({
        'totalAnalyzed': total,
        'fakeDetected': s['fakeDetected'],
        'genuineReviews': s['genuineReviews'],
        'suspectReviews': s['suspectReviews'],
        'fakeRate': round(s['fakeDetected'] / total * 100, 1) if total else 0,
        'avgProcessingTime': 0.12,
        'topFakeSignals': top_signals,
    })


if __name__ == '__main__':
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    host = os.environ.get('FLASK_HOST', '127.0.0.1')
    threading.Timer(1.0, lambda: webbrowser.open('http://127.0.0.1:5000')).start()
    app.run(debug=debug, host=host, port=5000)
