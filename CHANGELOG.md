# Changelog

## [0.4.1](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.4.0...career-hunter--v0.4.1) (2026-12-22)


### Bug Fixes

* reject non-finite salary bounds before aggregation ([#74](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/74)) ([3459612](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/3459612fd14b163340e082ffc5db3c16d5e164d7))

## [0.4.0](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.6...career-hunter--v0.4.0) (2026-12-12)


### Features

* add portfolio skill that drafts profile entries from public GitHub repos ([#72](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/72)) ([11b688c](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/11b688c28f508cdd11104ba2edf646dcaac94d69))

## [0.3.6](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.5...career-hunter--v0.3.6) (2026-12-10)


### Bug Fixes

* **evals:** let setup and voice cases read the plugin's own files ([#69](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/69)) ([8fc1aa6](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/8fc1aa68760263125a33ec83787fc88ac9ba754e))
* **evals:** mock Djinni and Gmail so MCP tool graders can fail ([#66](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/66)) ([bbb75e5](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/bbb75e57e03e60724dcb3766c205a28c96e6c3d5))
* **gate:** check every line of multi-line shell commands ([#68](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/68)) ([b450fae](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/b450fae6153b363d12462bb0187a567964ecbc23))

## [0.3.5](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.4...career-hunter--v0.3.5) (2026-12-10)


### Bug Fixes

* **routines:** enforce terms records, give headless runs a clock and a fresh run folder ([#53](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/53)) ([9c76df2](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/9c76df2584f0993bdaeff8779577e132cc724d10))

## [0.3.4](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.3...career-hunter--v0.3.4) (2026-12-07)


### Bug Fixes

* **routines:** score and browse consented boards in headless runs ([#50](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/50)) ([206406c](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/206406cb38410551983cde5fd0314e14590e9203))

## [0.3.3](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.2...career-hunter--v0.3.3) (2026-12-07)


### Bug Fixes

* **gate:** ask instead of deny for Drive create, copy and update ([#48](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/48)) ([8be50fe](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/8be50fe3ede42fe12e7aefe6986f53fb2d453dd5))
* **gate:** let private calendar events through with a confirm prompt ([#46](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/46)) ([37febd9](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/37febd99a6e324555ec20474d1217bfa8d3d3821))

## [0.3.2](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.1...career-hunter--v0.3.2) (2026-12-06)


### Bug Fixes

* **gate:** treat heredoc file content, regex escapes and HTTP verbs as data ([#44](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/44)) ([c71396a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/c71396a12cea56a06c8d78b991efaaa4939c9e21))

## [0.3.1](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.3.0...career-hunter--v0.3.1) (2026-12-06)


### Bug Fixes

* **gate:** harden headless browsing, approval display and board sync ([#10](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/10)) ([4df3605](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/4df3605951b88ca33c3b3e31691416b4f3a69211))

## [0.3.0](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/career-hunter--v0.2.0...career-hunter--v0.3.0) (2026-12-06)


### Features

* **tailor:** ask which CV file the owner will send, DOCX or PDF ([#5](https://github.com/MichaelSyvovol/gamedev-career-agent/issues/5)) ([fd9c5c7](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/fd9c5c774adba60ae414a436ac9d85e26bb6726d))

## [0.2.0](https://github.com/MichaelSyvovol/gamedev-career-agent/compare/v0.1.0...v0.2.0) (2026-12-05)


### Features

* account assistant that stops before every owner-only step ([0920a19](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/0920a19594596f3ad96ad06b14d2beeda2cf3da3))
* board approval turns gated actions into an owner prompt ([d0ffce9](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/d0ffce99ba25982f73c600332fe36573fd63ac39))
* board artifact skill with sync and fallback ([061c61e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/061c61e98de8ca69598624e7f764a7a5f47bd295))
* board cards, validated owner moves and static fallback ([afb8181](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/afb818178cc15ef38b303b9317a1ee41084ce755))
* board Today and Settings tabs ([2d8a7e6](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/2d8a7e6a8b23d975730d865a8ec1274ebb23c4ee))
* cards move to applied after a confirmed send or allowed final submit ([0863924](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/0863924b7f90702d5b1aa5de6b28eea09b2312d2))
* company research skill, agent, salary/legitimacy script; DOU and InGameJob terms recorded ([5ad0291](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5ad0291ae83f4d2b1cc2fd647cc9c6f157b34cc0))
* daily summary and Today doc ([a475292](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/a475292e1225a2b8db1f3b2ecaa644243d167db6))
* DOCX CV to PDF with page-count and font checks ([1d41569](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/1d41569a7985bd97b14d5f0f0d3f59e9bf5732b6))
* expand gamedev source registry from the owner's guide ([1ed4e1a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/1ed4e1ab3336691e711667de373303cbc69f4053))
* follow-up events with evidence and undo ([e63ff16](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/e63ff1669e1f6035a700699036dd47b430e26204))
* follow-up reader agent and skill (read-only) ([7e5b1a3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/7e5b1a33355b0737eda9cedebd2ddc9fa69bfabd))
* gate asks before outbound shell commands; more outbound MCP verbs gated ([60db044](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/60db04436aeeb3f004d66a0fd41e95b455a899e8))
* gate asks for every scheduler change; never-allow test ([eebb815](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/eebb81519cbb3387de7583df683e8e0533b17c9d))
* Gmail job-newsletter source ([3f8b2c0](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/3f8b2c0a4f48381e911760df8bb332e7ab91f640))
* headless routine runner with a fixed, tested permission set ([252fcda](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/252fcda03ee930c26558745a82f660918d027546))
* learn voice from a LinkedIn data export ([0718e89](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/0718e89c2871b00393023d2ab87e327fd8ba2789))
* **m2:** fact-check, draft shape, voice and render modules; M2 eval scenarios ([1b1d3b3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/1b1d3b308cb312247b65dc3e961253e00c8f6baf))
* **m2:** job folder, factcheck and render CLIs, gate allows own M2 scripts ([adbaa2a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/adbaa2a84ca756428f43abc78302e77732c17c27))
* **m2:** tailor and cv-fact-checker agents, tailor and voice skills; longer voice eval samples ([30659bb](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/30659bb3e1210de3795e2c7c12954fc7c407efd1))
* opt-in slow browser mode for boards that forbid automation (owner-only opt-in, pacing, daily cap, cooldown) ([ee2e998](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ee2e998901656a80e85b33535839a9e9999bff7d))
* pdf.py prints cv.html to PDF with an installed Chrome or Edge, no new dependency ([f382b01](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f382b01eb88b427c892abd386c474c08f2d39fb2))
* per-site browse limits, consent scope and a persistent read queue ([2b51e11](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/2b51e110da5b7fc2b2ce5fd3f121f24cf6655f97))
* pipeline, setup, fixtures; fix review findings in gate, filters, tracker ([760aaba](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/760aaba94594e0484dd68f2d221860b55a8b045c))
* plaintext, dedupe, filters, scoring, queries, approval gate, tracker and report ([f48032b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f48032b32a13b22f30162dd89c2372ce78e6e2d6))
* plugin skeleton, models, data folder, doctor ([2c0225a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/2c0225aaa934f223c1ef8e0c820f49cf705c2097))
* posting store skips postings seen in earlier runs ([ea14de4](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ea14de4e6c64dbbc05174abba5146566451d9cca))
* posting-auditor agent, skill references, Ukrainian triggers, auditor evals ([e3e5aee](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/e3e5aee0b462e9154f661fc6f581d6dc39b01c29))
* postings the source marks as already applied are skipped with reason already_applied ([36a9b72](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/36a9b72a1f464cab2bc1c907d4ec9efeac7e15fb))
* read and write the owner's DOCX CV template without changing its structure ([051ee81](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/051ee81ebb469f5ce12e401a24acef114b92d478))
* routines skill; doctor and session hints; live headless check template ([80e876b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/80e876b442a010167d7efc044bd7ed321a3803e4))
* salary market matrix with sources ([62c974c](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/62c974cb67861edb7d895b6a6defab961df8bdc0))
* SessionStart hook states the approval rules ([5243b03](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5243b030fa2f52e96cbae00e6cd8cc9f5be2fc51))
* setup asks for watchlist, communities, consents, LinkedIn export, accounts, board ([0e5dab7](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/0e5dab739a5c124dec9e7b2ac14673b61f3869cf))
* setup imports the owner's CV template (Google Doc or DOCX) ([32e9e86](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/32e9e8606296268e9139c8b8718faddca42c37bd))
* skills, agents, docs, evals, dedupe fixes ([f3d6ca5](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f3d6ca535b0111d8d77b636e82ab86a33eb41c14))
* sources preset covers the owner's guide and sorcery.gg ([56b6317](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/56b63170d880d595031a0e79db13c2eeed03908f))
* tailored CVs follow the owner's template ([99384eb](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/99384eb6a13565c618da0c69c0034931427492c2))
* Telegram channel and group sources, Facebook groups in browser mode ([4c58d64](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/4c58d6489b551f660ae48c27d3ad1b6dae78b762))
* Telegram importer accepts a folder and the full-export layout; Ukrainian eval runs 6 ([c7a402e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/c7a402e720084bce9baec1afd8975678a015710d))
* Ukrainian drafts for Ukrainian postings, Telegram export import, research flow fixes ([e9ea07d](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/e9ea07dfd584dc2db76c84886b242a6eb6e6dd05))
* validated settings.json ([56e1359](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/56e13592ea8a1a48c939006dc5bd6e2b84f2a8f7))
* watchlist and accounts list --json; board skill pushes both tabs and applies page watchlist changes ([2c3dfac](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/2c3dfacae27675a3a7a753a2a62c9520a72cb32d))
* watchlist with ATS job APIs and 50 preset studios ([5c8261a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5c8261ad38c53b02a4062606b70d951c550f81a7))


### Bug Fixes

* &lt;data&gt;/settings.json is written only by settings.py and board.py pull ([cd60312](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/cd6031217127c98b36ddaa6423fb4d390077401f))
* a site consent covers its subdomains ([10df62d](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/10df62db8eaeb83ccfc71f423e728ee0b347a578))
* accept list location_terms from discover; discover documents the string type ([f5e2bc0](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f5e2bc064f8bf937b98edb1e96e5226c19b4e85e))
* account agent blocks both Djinni tool prefixes ([f83d713](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f83d7139d884b7d2290396b1f7c0fba5d927b669))
* accounts allow-list, profile url host check, agent tool limits ([5e39f44](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5e39f4402430f52ebcf9f53ad4936ce7eb4a3b49))
* approval checks parse recipients strictly, allowlist board keys, skip bad records ([dd54158](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/dd54158cf72cbffc02dc79bc19688c70a6ed8141))
* auditor reads the CV, scripts run as plain commands; live run on InGameJob and GameDev DOU ([3f8bcc8](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/3f8bcc8263a360569794d02fc901717518b7236c))
* board approval binds body and cover letter, refuses drafts by id ([9305326](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/93053260e1371a2792accc131c148a4fd82c9964))
* board approval body-link check requires a newline before the cv link ([50f70eb](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/50f70eb9574717815631e95190e4e40fd60b6e20))
* board approval needs complete drafts, link scheme check, known share from run results ([ed568dd](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ed568dd6386ed2223a273641340c7d405fbf8f19))
* board exports draft hash and payload, page checks them before send ([be04505](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/be0450588722b12b95a21dc40f395d48162441ba))
* board finds drafts under tracker id or a recorded alias ([c42f346](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/c42f346c2f55cba67533cfcde6836e1037d78b76))
* board flows left to right, status chips jump and highlight ([dd7262f](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/dd7262f123b2047b3278f0423367347e08687701))
* board Settings tab uses a hash claude.ai does not reserve ([9e3212b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/9e3212b47dc44fd251a1ca7b821d06363a5ba0d1))
* board stars come from the stored watchlist posting; board approval carries the typed recipient to the Gmail gate ([5519645](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5519645e35f1a13fe0353828f816edc874a66554))
* bound error lines in summary text ([7d16e2b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/7d16e2b593a5d83c5b333704f769de1b1901105a))
* browse_budget optin accepts --yes for shells without stdin (still needs a terminal) ([f2172a3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f2172a3203569f2c18a185df462641babfac91ca))
* browse_budget parses on Python 3.10, www. shares consent ([ef49763](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ef49763554753c13304120a6d560711d584a14f4))
* compare path names the way Windows opens them ([8b802d9](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/8b802d984ae194ed0b7022de74c5c02e3b2fdcf7))
* confine headless routines: normalised own-script paths, protected session config, browse consent, atomic lock ([8279190](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/8279190d1ade098dd43a12abd7dd79b01414eed8))
* deny headless shell commands that are not an exact plugin-script call ([e5e5270](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/e5e5270c057d6278a542ab52a4e979419afbfc14))
* discover refuses scraping first; gate eval grader matches session limits ([de7bee0](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/de7bee02025b9d22e9715eb2c84e7cafd252918e))
* Djinni get_conversation with mark_as_read asks (headless: deny) ([e85bcc8](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/e85bcc8c70d826904830dd6ff06633d148158b5e))
* evaluate skill must wait for every subagent before ending the turn ([8545115](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/854511539b1242bb28783f729e7278c10816070d))
* factcheck checks each quote against one CV text at a time ([5aeee6e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5aeee6e8f4a75fd5d594aa98408dae264b5c18df))
* final submit only for clicks and Enter, hook checks board approval, stricter reason labels ([cfff2f8](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/cfff2f8b892f95ae88e6620fe27ec6c999f5e9a7))
* final-review findings (gate allowlist, tracker set, sources columns, cv_path, dedupe), harness proposal ([0693c65](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/0693c6592a7a8d11b2bfc3146ee65b1fdccf1611))
* final-review minors ([84613ef](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/84613ef1f04d1e23e4c9a066a627b26520c98f0f))
* follow-up refuses owner messages, pre-application mail and platform domains; locked log ([aa6f5fe](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/aa6f5fef496de387c1dec7d589c314116762f9c9))
* follow-up skill run folders, Gmail-only scope, Djinni mapping, eval bans ([00bc155](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/00bc1557a0d2c376161914166ba7d9ec1d98b930))
* gate asks for PowerShell scheduled jobs and escaped scheduler names ([fff6a43](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/fff6a438cc09c6d417c836b2b4c50afff654604c))
* gate browser batch, dialog and tab tools and script addresses ([f2b815b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f2b815bc433a2d9ebca53e289ba8b22af95307d2))
* gate browser uploads again, PowerShell asks only on network cmdlets ([4cf375d](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/4cf375dd80d53b3dec0f9212f7e183739c9d4c7c))
* gate closes quote and path-spelling bypasses, drops read-only false positives ([5820386](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/58203867d331561a4bd1345647c97122d224c10b))
* gate maps Djinni ids and Gmail recipients to board approvals ([5e9e45e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5e9e45e7af20a29ba710853945d654fed455dff2))
* gate MCP tools by every word of the action name ([260a0af](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/260a0af83aaaabc3edc48cdce919f768657eb928))
* Gmail drafts ask, research matches browser mode ([d909440](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/d9094405ba48b7f894f80356224beaa14c899657))
* gmail links drop private hosts, consistent form, stricter mark-scanned ([a60da7a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/a60da7acc6024400f27adf529ca33d21bd44a908))
* hard 4096 cap and stale summary refusal ([30f6c48](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/30f6c48e84f42ba67a4eda6e0b2a25160f292f4c))
* harden gate paths, outbound shell and tool ordering ([fccb705](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/fccb705b4c36fde7adeb58cf52cec530fae4b1c2))
* harden settings validation (ascii digits, int version, deep JSON) ([6fd5dfc](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/6fd5dfc42edb55a548b956bc3ebe1c0c5ebe3269))
* headless bare-name checks, UNC and volume aliases denied, per-run empty cwd ([ee178dc](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ee178dc684c62d51a9272dd39d23300ab71f5d8a))
* headless runbooks without web reads; routines record --removed; doctor warns only when installed ([97d7f6c](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/97d7f6cfbad8a5b4132ae8d6408756dd923e9ab5))
* headless-safe query history and HTML conversion ([2ebf14a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/2ebf14a72a142bb7918f105bfe0d6d7a8410498d))
* linkedin import identifies the owner by sender profile URL, not mailbox folder ([f5fd0fd](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f5fd0fdde3c7af5592dc34212bb42e35c040caf6))
* linkedin import keeps only sent owner texts, drops template copies, reads application answers ([72c67a3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/72c67a37f62df07663234408330afa410bce619e))
* new outbound verbs ask, owner-facing servers exempt ([ae6412a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ae6412a81473eb91a0e1bca45cd6f355fbbf4d68))
* og:title quotes matched in pairs ([eac22f9](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/eac22f91ee17f8e56e15e1143336fe63c2684237))
* own-script args reject Claude config paths and % ^; importer never overwrites samples; refresh stale verification docs ([65ecd4e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/65ecd4e401aa6422de347e53375222cb60c81176))
* own-script arguments are an allowlist; device prefixes, CLAUDE*.md and strict headless URLs ([a7debf4](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/a7debf4af98fbe7cf4260f1b996fd024ef8209c9))
* owner-only command check ignores commit messages and read-only git ([f357907](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f3579074d0c098d997ce5b7204ead077d33f2938))
* owner-only commands run in the owner's own terminal, not with ! ([629757f](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/629757f7232f7d3ed69a264b271f7659fd497281))
* PDF refusals remove stale cv.pdf, bounded parsing, converter timeout kills the tree ([dc5720a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/dc5720ab07b42b5653c4e9d6af698454cae7bd92))
* plaintext.py --in prints one error line for an unreadable file ([889ad56](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/889ad56467d317aa02382879ce7a2dd3a86b3b70))
* public https links only, atomic writes for queue, consents, salaries and approvals ([5e79b92](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5e79b9220f7786414a64b00885a16ccceb7771ba))
* read javascript: and data: addresses the way a browser parses them ([438ee61](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/438ee61e1e58272e553f087b734f55d34f785cbe))
* record the recipient domain for applications sent from the board ([5d7a28d](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/5d7a28d732a5cab36641e8048b33c98ef85254ff))
* refuse owner-only CLIs on a NUL stdin and deny them in the gate ([400ec38](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/400ec38af803938267c53455c601a30096e521f0))
* refuse unknown or non-page board settings, keep refused records, card undo ([dfb537e](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/dfb537e90643eed6f7c6867795904902c3777c10))
* route every drafts-folder lookup through one alias-aware resolver ([10294a9](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/10294a9eba5b6c0e1f17e64b0229286e5ecef8c2))
* salary matching by words, honest source stats, gross/net basis ([72ec7d3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/72ec7d3ea07aaedc558058366ba04e59aa56b32b))
* sanitized final-submit reason, click-only submit detection, safer applied rollback ([943b1c7](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/943b1c7006b4a16e3a8a45dc6e699571a4ea8f00))
* setup consent commands with absolute path, clearer scopes, backfill in gate ([f8f9859](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/f8f9859aadc1b3e8f3f94a4f106e863d5003794c))
* store location-aware seen check, audit after provisional score ([c093a69](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/c093a696737c1319f57ee2cf84b0a1ce748b21d0))
* summary window tolerates a coarse clock; trailing-dot check is Windows-only ([6ef35b0](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/6ef35b0c296692121f086a3b9546894a662973a6))
* summary window, failed-only errors, filtered-out, utf-16 cap ([9aee3f3](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/9aee3f38f3768f568e1a57bfe51e2bc8090009f2))
* telegram language falls back to ru for any Cyrillic ([b3ba213](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/b3ba213b792b7dc01ea8b19dba6c61186bfbb9fb))
* telegram placeholders keep distinct postings apart ([a04d678](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/a04d678cd82160e2dda97536333bf504efc11be3))
* telegram postings carry a company, skip reply quotes, tighter job detection ([a64a4d6](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/a64a4d67cbc79e548c8baf9afd36cbd8a877d4aa))
* Telegram titles skip promo lines; links unescaped ([409bf97](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/409bf970d7f9d8731c2f4a53f22de4d71636c644))
* template import writes docx last, doctor checks all three files, b64 tolerates line breaks, setup keeps cv_template ([193d671](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/193d671c9931dadf9e60def0c802d0561a5d4ce7))
* template plan keeps blocks contiguous, approval binds cv.docx and cv.pdf, PDF sidecar, factcheck reads template text ([3c9f8ca](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/3c9f8cae10b3e422ec5e17c1055df9d2b67803d5))
* template validation allows unchanged empty bullets, numbered custom styles, part size cap ([625fa7b](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/625fa7b52c9d2635fabe981d9fc6c6d840e9b2af))
* tracker accepts --data-dir; tailor uses the pipeline id for the tracker row ([392b1b5](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/392b1b5c3f523e7cd9b060304f1441be849debfe))
* url checks reject numeric host forms and empty userinfo ([fd920d8](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/fd920d8bc032c485dd428288b685071bbe382548))
* voice label never exceeds the profile's own confidence; skill notes on draft language ([6a2a650](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/6a2a650d31cf37d4f6d32f26b3368f0930d9a44a))
* voice profile and label follow the posting language; borrowed profile support ([488974a](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/488974ade9da4ba406d94856487b40c7d85854ce))
* watchlist fetch survives bad payloads, https-only redirects, star as band tiebreak ([ccb5b34](https://github.com/MichaelSyvovol/gamedev-career-agent/commit/ccb5b347e932be333b5c856fa21b45490e15335a))
