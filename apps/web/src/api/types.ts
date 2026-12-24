// Aliases over the types generated from the API's OpenAPI document. Run
// `npm run gen:api` after refreshing openapi.json; never edit shapes by hand.

import type { components } from './schema';

type Schemas = components['schemas'];

export type Appointment = Schemas['AppointmentResponse'];
export type Caller = Schemas['CallerResponse'];
export type ChatHistory = Schemas['ChatHistoryResponse'];
export type ChatMessage = Schemas['ChatMessageResponse'];
export type ChatRequest = Schemas['ChatRequest'];
export type ChatResponse = Schemas['ChatResponse'];
export type Check = Schemas['Check'];
export type CodeSent = Schemas['CodeResponse'];
export type Config = Schemas['ConfigResponse'];
export type Patient = Schemas['PatientResponse'];
export type Readiness = Schemas['ReadinessResponse'];
export type Table = Schemas['TableResponse'];
export type Thread = Schemas['SessionResponse'];
export type TraceEntry = Schemas['TraceEntryResponse'];

// The API sends these as plain strings.
export type Route = 'crm' | 'rag' | 'direct' | 'web_search';
export type Verdict = 'proceed' | 'cache_hit' | 'out_of_scope' | 'emergency';
