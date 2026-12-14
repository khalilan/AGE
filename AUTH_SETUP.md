# Supabase sign-in setup

AGE is a static GitHub Pages site. Password verification and optional Google
Authenticator (TOTP) are handled by Supabase Auth; the browser contains only
the project's public anon key. Never put a Supabase `service_role` key in this
repository.

1. Create a Supabase project and enable email/password sign-in.
2. In Authentication → URL Configuration, add the deployed AGE URL to Site URL
   and Redirect URLs.
3. Create the AGE user in Supabase Authentication. Public self-registration is
   not enabled by this app.
4. Copy the project URL and public anon key into `auth-config.js`. Keep this
   file limited to those public values.
5. Open AGE, sign in with the user's email and password, then choose
   **فعال‌سازی TOTP** and scan the QR code with Google Authenticator.

Until the project URL and anon key are configured, AGE deliberately stays
locked. Supabase Auth handles password checks, sessions, and TOTP challenges.
The market JSON files are public by design; portfolio balances and transactions
remain in the browser's Local Storage and are not uploaded to Supabase.
