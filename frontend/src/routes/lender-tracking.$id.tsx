import { createFileRoute, redirect } from "@tanstack/react-router";

export const Route = createFileRoute("/lender-tracking/$id")({
  beforeLoad: ({ params }) => {
    throw redirect({
      to: "/payernt/tracking/$id",
      params: { id: params.id },
    });
  },
  component: () => null,
});
