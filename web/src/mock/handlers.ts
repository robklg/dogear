// The mock API: the handlers that are generated from the HTTP contract. Where
// their random data would contradict a request, a handler before them answers
// as the core server does.
import type { RequestHandler } from "msw";

import {
  getDogearMock,
  getStartReadingSessionMockHandler,
  getStartReadingSessionResponseMock,
  getStopReadingMockHandler,
  getStopReadingResponseMock,
  getSubmitSummaryMockHandler,
  getSubmitSummaryResponseMock,
} from "../api/generated/client.msw";

export function mockApiHandlers(): RequestHandler[] {
  return [
    // The answer to a write names the reading session of the request.
    getStartReadingSessionMockHandler(({ params }) => ({
      ...getStartReadingSessionResponseMock(),
      id: params.readingSessionId,
    })),
    getStopReadingMockHandler(({ params }) => ({
      ...getStopReadingResponseMock(),
      id: params.readingSessionId,
    })),
    getSubmitSummaryMockHandler(({ params }) => ({
      ...getSubmitSummaryResponseMock(),
      id: params.readingSessionId,
    })),
    ...getDogearMock(),
  ];
}
