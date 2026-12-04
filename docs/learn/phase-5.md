# Phase 5: the web app

## What we built

A single-page app for the whole journey: sign up, upload a resume, paste a job, see the match, do an
interview and read the report.

```text
/              landing page
/login ...     sign-up, login, forgotten password
/app           your interviews
/app/setup     resume, job, match report, kind of interview
/app/interview/:id
/app/report/:id
```

## Key concepts

**Single-page app.** The server sends one HTML file and JavaScript. The router then changes the page
without loading a new document. So the web server must answer every address with `index.html`
(`vercel.json`, `nginx.conf`), otherwise a reload on `/app/setup` would be a 404.

**Code splitting.** `lazy: () => import(...)` puts each page into its own file. A visitor of the landing
page does not download the interview room.

**Server state and client state.** Data that belongs to the server (interviews, resumes) is only borrowed:
it can be old, loading or failed. TanStack Query keeps it in a cache and knows these states. What belongs to
the page (a draft, an open dialog) is normal `useState`.

**Generated types.** FastAPI describes the API in an OpenAPI file. A tool turns it into TypeScript types. If
the server renames a field, the client no longer compiles, instead of failing in front of a user.

**Access and refresh token.** The access token is in memory and gone after a reload. The refresh token is in
localStorage, and a new access token is fetched with it. It works only once, which leads to the next point.

**Lock across tabs.** Two tabs with an expired token would both send the same refresh token, and the server
would take that for theft and end all sessions. `navigator.locks` is a lock shared by all tabs of a site.
The second tab waits, then finds the new token.

**Reading a stream with fetch.** The response body arrives in pieces that can end in the middle of an event,
or even of a letter. `sse.ts` collects them in a buffer and cuts it at empty lines. What comes after the
last empty line stays for the next piece.

**Content security policy.** A rule in the page that says where scripts may come from and which servers may
be called. If someone managed to inject a script, the browser would not run it.

**Accessibility.** Real buttons and labels, visible focus, text for screen readers where colour or position
carries meaning. After an answer the focus moves to the score, because the form that had it is gone.

## Files to read, in order

1. `client/src/app/routes.tsx` and `layouts.tsx`: pages, and who may see them
2. `client/src/lib/auth.ts`, then `api.ts`: tokens and every request
3. `client/src/lib/sse.ts`: the event stream
4. `client/src/features/interview/queries.ts`, `use-question-stream.ts`, then `interview-page.tsx`
5. `client/src/features/setup/setup-page.tsx`
6. `client/src/test-utils.tsx` and `features/interview/interview-page.test.tsx`
7. `.github/workflows/ci.yml`: the jobs `client` and `contract`

## Rejected alternatives

- **Next.js:** its strength is rendering on a server. Our pages are behind a login, and we already have a
  server in Python. A static app is simpler and free to host.
- **Redux or another global store:** decision 34.
- **Refresh token in a cookie:** decision 31.
- **`EventSource` for the stream:** it cannot send an `Authorization` header, so the token would have to be in
  the address and end up in logs.

## Interview questions

1. **Where do you store the tokens, and why?** Access token in memory, refresh token in localStorage with
   single use and theft detection. An httpOnly cookie would be safer against injected scripts, but the app
   and the API are on different sites, where browsers block such cookies. With one domain I would switch.
2. **What happens if five requests get a 401 at once?** Each asks for a refresh, and the lock lets one go
   first. The others then see that the access token has changed and use it. One refresh, five repeated
   requests.
3. **How do you show text while it is being written?** The server sends events, `fetch` gives me the body as
   a stream, a small parser returns whole events, and each piece is added to the state.
4. **What if the connection drops in the middle?** The user sees a message and "Try again". The server has
   finished the question in the background, so the next stream returns the same one.
5. **How do you keep client and server in step?** Types generated from OpenAPI, and a CI job that generates
   them again and fails if the result differs.
6. **Why is the route guard not a security feature?** Anyone can change JavaScript in their own browser. The
   guard only avoids showing an empty page. The API checks the token and the owner on every request.
7. **What does the user see when the free server sleeps?** If the first answer takes over three seconds, a
   notice says that the server is waking up. My first version missed the case after a reload, because the
   token refresh did not use the same function. A browser test with a delayed server showed it.
8. **How do you test the client?** Component tests render the real routes and replace only `fetch`. They click
   and type like a user and look for text and roles, not for CSS classes. Full browser tests come in Phase 7.
9. **Why does a failed refresh not replace the page with an error?** The data is at most a little old, which
   is more useful than an error. Only a failed first load shows one.
10. **How did you handle log out?** It sounds simple, but as soon as the tokens were gone, the guard sent the
    user to the login page, with the old page as the target for the next user. Now the tokens are cleared
    first, and the move to the landing page comes after the guard and wins.

## Exercise

The timer allows three minutes for every question. Give HR questions two minutes. Find where the number is
used, decide where the rule belongs, and write a test that checks the time shown for an HR question.
