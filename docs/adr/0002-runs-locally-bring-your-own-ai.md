# JobHunt runs locally, and each candidate brings their own AI

JobHunt is an open-source app that each candidate runs on their own machine; there is no hosted version. It uses the candidate's own Claude or ChatGPT subscription, or their own API key. A hosted version would have to pay for every user's AI requests through one API key, and would hold strangers' CVs and Gmail app passwords, with the duties that come with keeping such data. Running locally keeps the cost and the data with each candidate, and lets them change the app to fit their own hunt. The cost is a harder start (Docker, an AI login, a mailbox password), which a Demo mode and a short video make up for.

## Considered Options

- A hosted web app with user accounts, to grow a user base: rejected, for the AI cost and the personal data above.
