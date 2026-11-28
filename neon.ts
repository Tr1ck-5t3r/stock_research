import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  // Postgres is the database service on every Neon branch. This policy keeps
  // the production branch unchanged and expires newly created dev branches.
  auth: false,
  branch: (branch) => {
    if (branch.isDefault) {
      return {};
    }
    if (!branch.exists) {
      return { ttl: "7d" };
    }
    return {};
  },
});
