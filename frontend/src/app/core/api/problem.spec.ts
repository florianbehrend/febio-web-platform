import { HttpErrorResponse } from '@angular/common/http';
import {
  MAX_UPLOAD_BYTES,
  NOT_SAVED_MESSAGE,
  SAVE_FAILED_MESSAGE,
  UPLOAD_TOO_LARGE_MESSAGE,
  isNotFound,
  toFormErrors,
} from './problem';

function problem(status: number, body: object): HttpErrorResponse {
  return new HttpErrorResponse({ status, error: { type: 'about:blank', status, ...body } });
}

describe('toFormErrors (REQ-SI-092)', () => {
  it('maps each 422 field error to its form field', () => {
    const error = problem(422, {
      title: 'Unprocessable Content',
      errors: [
        { field: 'body.name', message: 'Enter a name.' },
        { field: 'body.parameters.c10_mpa', message: 'Must be greater than 0.' },
      ],
    });
    expect(toFormErrors(error)).toEqual({
      fieldErrors: { name: 'Enter a name.', 'parameters.c10_mpa': 'Must be greater than 0.' },
      formError: null,
    });
  });

  it('REQ-GR-053: a 412 answer returns the extension members', () => {
    const stale = {
      current_version: 8,
      last_changed_by: 'Bert',
      last_changed_at: '2026-12-03T14:02:00Z',
      last_changed_by_me: false,
      last_change_source: 'request',
      changes_since: 2,
    };
    expect(toFormErrors(problem(412, { detail: 'Changed.', ...stale }))).toEqual({
      fieldErrors: {},
      formError: NOT_SAVED_MESSAGE,
      stale,
    });
  });

  it('REQ-GR-053: a 412 answer without them shows its detail', () => {
    expect(toFormErrors(problem(412, { detail: 'Changed.' }))).toEqual({
      fieldErrors: {},
      formError: 'Changed.',
    });
  });

  it('REQ-GR-075: a 428 answer, which only a broken client gets, shows the general sentence', () => {
    expect(toFormErrors(problem(428, { detail: 'Send the version.' })).formError).toBe(
      SAVE_FAILED_MESSAGE,
    );
  });

  it('keeps the first message of a field and strips query and path prefixes', () => {
    const error = problem(422, {
      errors: [
        { field: 'body.name', message: 'First.' },
        { field: 'body.name', message: 'Second.' },
        { field: 'query.replace', message: 'Must be true or false.' },
      ],
    });
    expect(toFormErrors(error).fieldErrors).toEqual({
      name: 'First.',
      replace: 'Must be true or false.',
    });
  });

  it('puts a 422 without field errors, and messages without a field, at the form', () => {
    expect(toFormErrors(problem(422, { detail: 'Not valid.' }))).toEqual({
      fieldErrors: {},
      formError: 'Not valid.',
    });
    expect(
      toFormErrors(problem(422, { errors: [{ field: 'body', message: 'Send JSON.' }] })),
    ).toEqual({ fieldErrors: {}, formError: 'Send JSON.' });
  });

  it.each([409, 413, 415])(
    'shows the Problem detail of a %i at the place of the action',
    (status) => {
      const error = problem(status, { title: 'Refused', detail: 'The reason in plain words.' });
      expect(toFormErrors(error)).toEqual({
        fieldErrors: {},
        formError: 'The reason in plain words.',
      });
    },
  );

  it('says "Could not save. Try again." for network errors, 5xx and unknown values', () => {
    const expected = { fieldErrors: {}, formError: SAVE_FAILED_MESSAGE };
    expect(SAVE_FAILED_MESSAGE).toBe('Could not save. Try again.');
    expect(toFormErrors(new HttpErrorResponse({ status: 0 }))).toEqual(expected);
    expect(toFormErrors(problem(503, { detail: 'The job queue is unreachable.' }))).toEqual(
      expected,
    );
    expect(toFormErrors(new Error('boom'))).toEqual(expected);
    expect(toFormErrors(problem(409, { title: 'Conflict' }))).toEqual(expected);
  });

  it('isNotFound tells a 404 from other errors', () => {
    expect(isNotFound(problem(404, {}))).toBe(true);
    expect(isNotFound(problem(409, {}))).toBe(false);
    expect(isNotFound(new Error('boom'))).toBe(false);
  });
});

describe('upload size limit (REQ-SI-013)', () => {
  it('a 413 without a Problem body (the proxy refused the file) states the limit', () => {
    const fromProxy = new HttpErrorResponse({
      status: 413,
      statusText: 'Request Entity Too Large',
      error: '<html><body><h1>413 Request Entity Too Large</h1></body></html>',
    });
    expect(toFormErrors(fromProxy)).toEqual({
      fieldErrors: {},
      formError: 'The file is larger than the limit of 50 MB.',
    });
    expect(UPLOAD_TOO_LARGE_MESSAGE).toBe('The file is larger than the limit of 50 MB.');
    expect(MAX_UPLOAD_BYTES).toBe(50 * 1024 * 1024);
  });

  it('a 413 with a Problem detail keeps the server sentence', () => {
    const fromApi = new HttpErrorResponse({ status: 413, error: { detail: 'Too large: 50 MB.' } });
    expect(toFormErrors(fromApi).formError).toBe('Too large: 50 MB.');
  });
});
