// Fixture for scripts/check-eslint-rule.mjs (REQ-SI-091). Not part of the app: every
// statement below must be reported when it appears outside src/app/core/api.
import { HttpClient } from '@angular/common/http';

export function load(http: HttpClient, setupId: string) {
  http.get('/api/v1/setups');
  return http.get(`/api/v1/setups/${setupId}`);
}
