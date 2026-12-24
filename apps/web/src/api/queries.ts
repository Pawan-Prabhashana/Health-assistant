import { QueryClient, useQuery } from '@tanstack/react-query';

import { api, ApiError } from './client';
import type { Caller } from './types';

export const keys = {
  config: ['config'],
  caller: ['caller'],
  threads: ['threads'],
  history: (threadId: string) => ['history', threadId],
  appointments: ['appointments'],
  readiness: ['readiness'],
} as const;

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        // A 4xx will not change on a second attempt.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
}

export const useConfig = () =>
  useQuery({
    queryKey: keys.config,
    queryFn: ({ signal }) => api.config(signal),
    staleTime: Infinity,
  });

export const useCaller = () =>
  useQuery({
    queryKey: keys.caller,
    queryFn: ({ signal }) => api.caller(signal),
    staleTime: Infinity,
  });

export const useThreads = (enabled: boolean) =>
  useQuery({ queryKey: keys.threads, queryFn: ({ signal }) => api.threads(signal), enabled });

export const useAppointments = (enabled: boolean) =>
  useQuery({
    queryKey: keys.appointments,
    queryFn: ({ signal }) => api.appointments(signal),
    enabled,
  });

/** Record a change of identity and drop everything that belonged to the old one. */
export function changeCaller(client: QueryClient, caller: Caller): void {
  client.setQueryData<Caller>(keys.caller, caller);
  client.removeQueries({ queryKey: keys.appointments });
  client.removeQueries({ queryKey: ['history'] });
  if (caller.kind === 'none') {
    client.removeQueries({ queryKey: keys.threads });
  } else {
    void client.invalidateQueries({ queryKey: keys.threads });
  }
}
