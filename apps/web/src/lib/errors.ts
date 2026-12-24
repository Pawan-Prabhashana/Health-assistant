import { ApiError } from '../api/client';

/** Say what happened and what to do next, in words a patient can use. */
export function explain(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return 'We could not reach the hospital assistant. Check your connection and try again.';
  }
  switch (error.code) {
    case 'unauthenticated':
      return 'Your session has ended. Sign in again, or start a new conversation as a guest.';
    case 'rate_limited': {
      const minutes = Math.ceil((error.retryAfter ?? 60) / 60);
      return `Too many requests. Try again in ${minutes === 1 ? 'a minute' : `${minutes} minutes`}.`;
    }
    case 'invalid_code':
      return 'That code is wrong or has expired. Check it, or ask for a new one.';
    case 'validation_error':
      return 'Something you entered is not valid. Check it and try again.';
    case 'session_limit_reached':
      return 'You have reached the limit of saved conversations. Delete one to start another.';
    case 'not_found':
      return 'This conversation no longer exists.';
    case 'connection_lost':
      return 'The connection dropped before the answer was finished. Try again.';
    default:
      return 'The assistant is not available right now. Try again in a moment, or call the hospital.';
  }
}
