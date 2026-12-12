# result-nu কিউ ড্যাশবোর্ড

result-nu.site-এর মেধা তালিকা অনুরোধের (কিউ) পরিসংখ্যান ও সরাসরি PDF
ডাউনলোড লিংক দেখার ওয়েব অ্যাপ। Vercel-এ static site হিসেবে চলে।

## অ্যাপে যা আছে

- পরিসংখ্যান: মোট অনুরোধ, তৈরি, অপেক্ষায়, বাতিল, কলেজ সংখ্যা,
  মোট শিক্ষার্থীর ফলাফল
- শীর্ষ ১০ কলেজ ও পরীক্ষা অনুযায়ী হিসাবের চার্ট
- সব অনুরোধের তালিকা — কলেজ/বিভাগ দিয়ে সার্চ, অবস্থা অনুযায়ী ফিল্টার
- তৈরি অনুরোধের পাশে সবুজ **“⬇ ডাউনলোড”** বাটন — ক্লিক করলেই ওই
  বিভাগের PDF সরাসরি ডাউনলোড হয় (`doc.php?t=<token>&f=pdf`).
  পাশের ছোট “ট্র্যাক পেজ” লিংকে অনুরোধের অবস্থা দেখা যায়।

## 🔒 পাসওয়ার্ড চালু করা (Password protection)

সাইটে পাসওয়ার্ড বসানো আছে `middleware.js`-এ, কিন্তু পাসওয়ার্ডের
মান কোডে নেই — সেটা Vercel থেকে দিতে হয়:

1. Vercel → এই project → **Settings** → **Environment Variables**
2. Name: `SITE_PASSWORD` — Value: আপনার পছন্দের পাসওয়ার্ড
3. Save করে **Redeploy** করুন (Deployments → ⋯ → Redeploy)

এরপর সাইট খুললেই ব্রাউজার লগইন চাইবে — username যেকোনো কিছু
(যেমন `admin`), password ওইটাই। **যতক্ষণ `SITE_PASSWORD` সেট করে
redeploy না করবেন, সাইট সবার জন্য খোলা থাকবে।**
পাসওয়ার্ড বদলাতে চাইলে env var-এর মান বদলে আবার redeploy করুন।

## ডাটা আপডেট করা

```bash
pip install requests
python3 result_nu_queue_stats.py
```

স্ক্রিপ্টটা result-nu.site-এর কিউ থেকে নতুন ডাটা তুলে
`queue-data.csv` ও `queue-stats.json` আপডেট করে (তৈরি অনুরোধের
token, track লিংক ও সরাসরি PDF লিংকসহ)। তারপর ফাইল দুটো এই
repo-তে push করলেই Vercel নিজে নিজে নতুন ডাটাসহ deploy করে দেবে।

## ফাইলসমূহ

| ফাইল | কাজ |
|---|---|
| `index.html` | ড্যাশবোর্ড (একটাই পেজ, সবকিছু এতে) |
| `queue-data.csv` | সব অনুরোধের ডাটা |
| `queue-stats.json` | পরিসংখ্যানের সারাংশ |
| `result_nu_queue_stats.py` | ডাটা তোলার স্ক্রিপ্ট |
| `middleware.js` | পাসওয়ার্ড সুরক্ষা (Vercel Edge) |
<!-- deploy trigger: 2026-12-12 15:34 Asia/Dhaka (SITE_PASSWORD env applied) -->
