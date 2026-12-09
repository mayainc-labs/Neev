# Brand splash and skeleton states

## Purpose

Show the Neev brand after sign-in while the application loads the user's ERP access. Show the shape of each screen while its data loads. Use the existing Neev visual system.

## Scope

1. Use `logo.svg` for the mark and `logo-text.svg` for the wordmark. These are the approved files in `PRODUCT.md`. The repository has no `logo-icon.svg` file.
2. Show the mark and wordmark together in a full-screen splash after Clerk sign-in. Keep the splash visible until the ERP `/me` request succeeds. Show a clear error and a retry control if that request fails. Do not use a fixed delay.
3. Add shared skeleton parts for page headers, lists, forms, and detail panels. Match the real layout and use the `rule-soft` color from `DESIGN.md`.
4. Replace blank Suspense fallbacks and plain `Loading…` views in the current ERP screens with suitable skeletons. Keep each empty state and error state distinct from its load state.
5. Add a rule to the frontend instructions: each new component with asynchronous content needs a skeleton that matches its layout. A load failure needs an error state.
6. Keep ERP permissions in the backend database. The splash must not show a menu before `/me` confirms access.

## Checks

- Check the sign-in transition, a slow `/me` response, a failed `/me` response, route changes, and a narrow phone view.
- Check that skeletons appear for pending data and that empty data still shows its empty state.
- Run the frontend build and `make check`.

## Boundary

This plan does not add an AI feature. The user did not name a ChatGPT task in the product.
