// The only module that calls the generated client. It turns HTTP answers into
// values that the logic understands.
import { getHealth } from "./generated/client";

export async function isServerHealthy(): Promise<boolean> {
  try {
    // The generated type promises the status 200. The network does not.
    const status: number = (await getHealth()).status;
    return status === 200;
  } catch {
    // No answer, or an answer that is not the contract's: the server is unreachable.
    return false;
  }
}
