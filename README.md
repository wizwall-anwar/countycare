# CountyCare

Case management webapp for a county Social Services department. Full README is written in block 9.

## Demo credentials: ROTATE BEFORE DEPLOY

`python manage.py seed_users` creates `caseworker`, `supervisor` and `itadmin`, all with the
password `demo1234`. That password is for local development only. Block 8 replaces it with
per-role passwords before anything is deployed.
