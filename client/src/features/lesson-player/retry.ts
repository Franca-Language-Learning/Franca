import { ApiError } from "../../api/client";

/** Tries a request again after a lost connection, and not after an answer from the server, such as a 501. */
export function retryLostConnections(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError) && failures < 2;
}
