# Testing with friends

A 15-minute test of ShotSpot on real phones, by people who didn't build it.
Send each tester the message below, then collect what they say in one place
(a GitHub issue with the **Tester feedback** form, or a reply you paste into
one).

Aim for about 10 people: a mix of Android and iPhone, some who'd use Hindi,
and at least one who isn't comfortable with technology.

## What to send (English)

> Hi! I built **ShotSpot**, a website that shows where films and series were
> shot. Could you try it on your phone for about 15 minutes and tell me what
> was confusing or broken? There are no wrong answers: if you got stuck, that's
> my mistake, not yours.
>
> **https://shotspot-by-aj.vercel.app**
>
> 1. Open the site. Without help, can you tell what it's for?
> 2. Find a film or series you like and open its page. Tap a filming spot.
> 3. On a spot's page, tap **Show map**, then **Open in maps**.
> 4. Upload a photo of a famous place (a screenshot from a film works too).
>    Did it guess right?
> 5. Tap **Near me** and allow your location. Is anything listed nearby?
> 6. On the same page, tap **Open camera view** (outdoors works best) and turn around slowly. Do the
>    arrows point the right way?
> 7. Optional: sign in with your email, save a spot, then find it again on
>    **My ShotSpot**.
> 8. Optional: try **Wrapped** with some holiday photos. (They stay on your
>    phone; nothing is uploaded.)
> 9. Switch to **हिन्दी** at the top. Does anything read oddly?
>
> Then answer:
> - What was the most confusing moment?
> - Was anything slow, broken or wrong?
> - What would make you open it again?
> - Your phone and browser (for example "Redmi Note 12, Chrome").
>
> Screenshots help a lot. Thank you!

## भेजने के लिए संदेश (हिन्दी)

> नमस्ते! मैंने **ShotSpot** बनाया है, एक वेबसाइट जो बताती है कि फ़िल्में और
> सीरीज़ कहाँ शूट हुईं। क्या आप इसे अपने फ़ोन पर लगभग 15 मिनट इस्तेमाल करके
> बता सकते हैं कि क्या समझ नहीं आया या क्या काम नहीं किया? कोई जवाब ग़लत नहीं
> है: अगर आप कहीं अटके, तो गलती मेरी है, आपकी नहीं।
>
> **https://shotspot-by-aj.vercel.app/hi**
>
> 1. साइट खोलें। बिना किसी मदद के, क्या समझ आता है कि यह किस लिए है?
> 2. अपनी पसंद की कोई फ़िल्म या सीरीज़ ढूँढें और उसका पेज खोलें। किसी शूटिंग
>    जगह पर टैप करें।
> 3. जगह के पेज पर **नक्शा दिखाएँ** दबाएँ, फिर **नक्शे में खोलें**।
> 4. किसी मशहूर जगह की फ़ोटो अपलोड करें (फ़िल्म का स्क्रीनशॉट भी चलेगा)। क्या
>    उसने सही पहचाना?
> 5. **आस-पास** खोलें और अपनी लोकेशन की अनुमति दें। क्या आस-पास कुछ दिखा?
> 6. उसी पेज पर **कैमरा व्यू खोलें** दबाएँ (बाहर सबसे अच्छा चलता है) और धीरे-धीरे घूमें। क्या तीर
>    सही दिशा दिखाते हैं?
> 7. चाहें तो: अपने ईमेल से साइन इन करें, कोई जगह सेव करें, फिर उसे
>    **मेरा ShotSpot** में ढूँढें।
> 8. चाहें तो: छुट्टियों की कुछ फ़ोटो के साथ **रैप्ड** आज़माएँ। (फ़ोटो आपके
>    फ़ोन पर ही रहती हैं, कुछ भी अपलोड नहीं होता।)
> 9. ऊपर **EN** पर जाकर अंग्रेज़ी भी देखें। क्या कुछ अजीब लगा?
>
> फिर बताइए:
> - सबसे ज़्यादा उलझन कहाँ हुई?
> - क्या कुछ धीमा, टूटा हुआ या ग़लत था?
> - क्या चीज़ आपको इसे दोबारा खोलने पर मजबूर करेगी?
> - आपका फ़ोन और ब्राउज़र (जैसे "Redmi Note 12, Chrome")।
>
> स्क्रीनशॉट बहुत मदद करते हैं। धन्यवाद!

## Collecting and acting on feedback

1. Put each tester's answers in a GitHub issue using the **Tester feedback**
   form (Issues → New issue). Never paste anyone's email address or exact
   location into an issue: the repository is public.
2. Label each problem: `bug` (broken), `confusing` (works but people got lost)
   or `idea`.
3. Fix first whatever two or more people hit. One person's idea can wait.
4. Close each issue with the commit or pull request that fixed it.

## What was checked before friends test (milestone 3.5)

Lighthouse, phone settings (slow 4G, mid-range CPU), on a production build:

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Home `/en` | 100 | 100 | 100 | 100 |
| Home `/hi` | 100 | 100 | 100 | 100 |
| Explore | 100 | 100 | 100 | 100 |
| Near me | 100 | 100 | 100 | 100 |
| Place (Gateway of India) | 87 (was 57) | 100 (was 96) | 100 (was 77) | 100 |
| Title (Iron Man 2) | 85 (was 59) | 100 (was 96) | 100 | 100 |

What changed:

- **Maps load when asked on place, title and star pages.** The map library is
  about 1 MB; it used to load straight away and froze a phone for over a
  second. Now a **Show map** button loads it. City pages still load the map
  when it scrolls into view, because there the map is the point.
- **Stronger orange in light mode** so links and buttons pass the contrast
  check (5.6:1, was 4.0:1).
- **Bigger tap targets:** map pins and feed links are at least 24 px.
- **Labels for the hidden upload inputs**, so screen readers name them.
- **Photos from Wikimedia load without cookies or a referrer**, which also
  fixed a browser warning.
- The remaining time on place and title pages is the photo itself
  downloading on a slow connection.
