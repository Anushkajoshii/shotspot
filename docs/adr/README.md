# Architecture Decision Records

Short notes on the big choices behind ShotSpot: what we chose and why.

| # | Decision |
|---|---|
| [001](0001-retrieval-not-classification.md) | Retrieval, not classification |
| [002](0002-film-look-augmentations.md) | Film-look augmentations |
| [003](0003-find-then-verify.md) | Two stages, find then verify |
| [004](0004-answer-only-known-spots.md) | Answer only for known public spots |
| [005](0005-gps-narrows-vision-decides.md) | GPS narrows, vision decides |
| [006](0006-model-and-index-ship-together.md) | Model and index ship together |
| [007](0007-onnx-int8-on-free-cpu.md) | ONNX int8 on a free CPU |
| [008](0008-weekly-batch-pipeline.md) | A weekly batch pipeline, not real time |
| [009](0009-llm-is-a-helper.md) | The LLM is a helper, not the product |
| [010](0010-privacy-by-default.md) | Privacy by default |
| [011](0011-link-dont-copy.md) | Link, don't copy |
| [012](0012-web-app-not-native.md) | A web app, not a native app |
| [013](0013-landmarks-before-filming-links.md) | Landmarks before filming links |
| [014](0014-separate-code-and-model-releases.md) | Code and model released on purpose, both recorded in git |
| [015](0015-cloud-run-for-the-api.md) | Google Cloud Run for the model API (superseded by 021) |
| [016](0016-nextjs-for-the-web-app.md) | Next.js for the web app |
| [017](0017-keypoint-reranking-not-shipped-yet.md) | Keypoint re-ranking is built and measured, but not switched on yet |
| [018](0018-calibrated-not-a-known-spot.md) | Calibrated "not a known spot" |
| [019](0019-weekly-job-reports-index-changes.md) | The weekly job refreshes data, not the model's index |
| [020](0020-opt-in-photos-for-training.md) | Photos for training only with a tick, per photo |
| [021](0021-render-free-for-the-api.md) | Render's free plan for the model API, with no card |
| [022](0022-one-city-in-depth.md) | One city in depth (Mumbai), not nine cities thinly |
| [023](0023-self-labelling-loop.md) | Visitor photos grow the search, once keypoints confirm the spot |
| [024](0024-mumbai-only.md) | Mumbai only |
| [025](0025-no-login-by-default.md) | No login by default: the bucket list works in the browser, accounts only sync |
| [026](0026-licences-a-business-may-reuse.md) | Only data a business may reuse: licence check, TMDB stills out, poster switch |
| [027](0027-photos-and-film-frames-apart.md) | Photos and film frames are measured apart, and both gate releases |
| [028](0028-fill-thin-spots.md) | Fill thin spots: photos found by location, and a public work list |
| [029](0029-shotguessr.md) | ShotGuessr: a daily game played in the browser |
| [030](0030-day-trips-filters-feed.md) | Day trips, map filters and an Atom changelog |
| [031](0031-frame-to-film-proposals.md) | Frame-to-film links are proposals until a person checks them |
| [032](0032-indian-language-wikipedias.md) | Filming spots from Hindi, Marathi and Gujarati Wikipedia, reviewed before going live |
| [033](0033-turnstile-terms-contact.md) | Turnstile on writes, terms of use, and one contact line |
| [034](0034-model-upgrades-measured.md) | Model upgrades measured: keypoints help but need more than the free server; Mumbai fine-tuning not promoted |
| [035](0035-wave-2-cities.md) | Wave-2 cities built and gated one at a time; Hyderabad and Chennai wait for more photos, gate kept |
| [036](0036-cloudflare-workers-for-the-website.md) | The website also builds for Cloudflare Workers: free, commercial use allowed |
| [037](0037-friends-test-fixes.md) | Blank photos, thin images and big uploads refused; Ask knows other names, off-topic questions and wrong places |
| [038](0038-resume-check-fixes.md) | Ask knows places by everyday names; clean film titles and years; hand-picked cover photos |
| [039](0039-full-screen-map-and-replayable-game.md) | One full-screen map with Surprise me, a flight to a random place or movie; a game to replay, with every score out of its total |
