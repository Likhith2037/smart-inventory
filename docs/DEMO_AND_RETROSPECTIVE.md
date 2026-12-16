# Demo and handover

Suggested recording: sign in as Manager; filter catalog by location; create product and edit with version; upload photo; receive stock; issue stock below threshold; show movement actor/history and low-stock report; import CSV; show forecast and purchase-order lifecycle; download PDF/Excel; sign in with an unassigned user and show denial; sign out and demonstrate old token rejection; show audit and test evidence. Use test data and mask secrets. Demonstrate actual email delivery only after configuring a provider and running jobs.

Record mentor's requested change, acceptance criteria, implementation commit and verification here when supplied. Mentor change: pending. Demo video: pending. Peer review: pending.

Retrospective draft: repeated missing environment variables and Windows/Render command confusion slowed setup. An ignored local .env, automatic loading and explicit separation of Windows runserver from Linux Gunicorn reduce repeated failures. Credential screenshots require rotation. Small API permission tests found mistakes before browser deployment. Next review should capture actual production observations, backup times, concurrency measurements and feedback rather than treating this draft as completed evidence.

AI usage note: code and documentation were assisted by ChatGPT/Codex and reviewed using automated tests in the packaging environment. Human review and staging acceptance are still required. No live model calls, API key use or token/cost measurements were performed. The shipped stock helper is deterministic. Do not describe it as a live AI chatbot.
