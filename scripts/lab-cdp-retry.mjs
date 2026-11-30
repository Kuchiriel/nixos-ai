// Retry com metadados preservados para auditors CDP.
// A operação deve abrir uma target nova a cada tentativa; em caso de timeout,
// o resultado final mantém initial_outcome/initial_error.
export async function retryWithFreshTarget(operation, attempts = 2) {
  let initialOutcome = null;
  let initialError = null;
  let initialDetails = null;
  const failures = [];
  for (let attempt = 0; attempt < attempts; attempt++) {
    try {
      const value = await operation(attempt);
      return {
        ...value,
        outcome: value.outcome || "clicked",
        initial_outcome: initialOutcome,
        initial_error: initialError,
        initial_details: initialDetails,
        failures,
        retried: initialOutcome !== null,
        attempts: attempt + 1,
      };
    } catch (err) {
      const failure = {
        outcome: String(err?.outcome || "timeout"),
        error: String(err?.message || err),
        details: err?.details ?? null,
      };
      failures.push(failure);
      if (initialOutcome === null) {
        initialOutcome = failure.outcome;
        initialError = failure.error;
        initialDetails = failure.details;
      }
      if (attempt + 1 >= attempts) {
        return {
          outcome: initialOutcome === "timeout" ? "timeout_after_retry" : `${initialOutcome}_after_retry`,
          initial_outcome: initialOutcome,
          initial_error: initialError,
          initial_details: initialDetails,
          failures,
          errors: [],
          error: initialError,
          action_ms: null,
          responded: false,
          retried: true,
          attempts: attempt + 1,
        };
      }
    }
  }
  throw new Error("retryWithFreshTarget sem resultado");
}
