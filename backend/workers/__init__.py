"""Background workers: long steps that run after the request has returned.

Each worker runs its jobs one at a time on its own background thread, inside
the API process. A job opens its own database session and saves its progress
as it goes, so if the process stops, running the job again picks up the rest.

* `embeddings`     embeds a video's questions (TEI).
* `transcription`  transcribes a video's answers (the transcription provider).
"""
