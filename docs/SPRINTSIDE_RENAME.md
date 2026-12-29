# SprintSide rename and URL cutover

Product branding and the GitHub repository are now SprintSide. The repository is https://github.com/Keyur53987/SprintSide.

## Compatibility

Existing database filenames, database roles, session cookie names, invitation storage keys and test environment names retain their legacy taskiq identifiers. They are deployment contracts, not product branding. Renaming them without migration can disconnect existing data or sessions. The local checkout directory can stay TaskIQ.

## Live address

The existing Render service is srv-d96d8e4vikkc73bmn0t0. At the time of this rename, its address remains https://ai-project-manager-f6yk.onrender.com. Do not assume renaming a service changes its assigned subdomain or that sprintside.onrender.com is available.

Before changing the live hostname:

1. Confirm the actual new address in Render. Preserve the existing service and database.
2. Add the exact new /api/auth/google/callback URL to the Google sign-in OAuth web client.
3. Add the exact new /api/integrations/meet/callback URL to the separate Meet OAuth client when enabled. Update Google Auth Platform branding/homepage where applicable; retain current callbacks during the transition.
4. Coordinate the Render hostname change with APP_URL set to the new HTTPS origin. APP_URL also controls allowed hosts, CSRF checks and invitation links. Do not deploy an unconfirmed hostname.
5. Verify readiness, sign-in/logout, invitation creation/acceptance, and Meet consent at the new address. Users will need to sign in on the new origin. Previously shared invitation URLs may need reissuing.
6. Update deployment documentation with the verified address. Remove obsolete OAuth callbacks only after verification.

GitHub repository renaming and public product branding do not complete this hostname cutover.
