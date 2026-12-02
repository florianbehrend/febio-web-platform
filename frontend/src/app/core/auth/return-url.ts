import { PRIMARY_OUTLET, Router, UrlTree } from '@angular/router';

/** URL of the sign-in screen; never a target after signing in. */
export const SIGN_IN_URL = '/sign-in';

export function isSignInPage(tree: UrlTree): boolean {
  return `/${tree.root.children[PRIMARY_OUTLET]?.segments[0]?.path ?? ''}` === SIGN_IN_URL;
}

/**
 * The page to show after signing in (REQ-AU-031). Only a path of this app is accepted: it
 * starts with exactly one `/` (not `//` or `/\`, which browsers treat as another host), has
 * no control characters, parses as a router URL and is not the sign-in screen itself.
 * Anything else gives the start page, so the query parameter cannot redirect elsewhere.
 */
export function safeReturnUrl(value: string | null | undefined, router: Router): string {
  if (
    !value ||
    !value.startsWith('/') ||
    value.startsWith('//') ||
    value.startsWith('/\\') ||
    hasControlCharacters(value)
  ) {
    return '/';
  }
  try {
    const tree = router.parseUrl(value);
    return isSignInPage(tree) ? '/' : router.serializeUrl(tree);
  } catch {
    return '/';
  }
}

function hasControlCharacters(value: string): boolean {
  for (let i = 0; i < value.length; i++) {
    const code = value.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) {
      return true;
    }
  }
  return false;
}
