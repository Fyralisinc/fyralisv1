import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { useEffect, useState, type ReactElement, type ReactNode } from "react";

// Standalone product components use the same query context as main.tsx.
// Each test render owns its cache; cleanup cannot leave requests or private data behind.
function ProductTestBoundary({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: false, gcTime: 0 } },
      }),
  );
  useEffect(() => () => client.clear(), [client]);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

export function renderProduct(ui: ReactElement) {
  return render(ui, { wrapper: ProductTestBoundary });
}
