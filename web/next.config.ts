import type { NextConfig } from "next";

// The create-next-app template also turns on cacheComponents. It's left out
// because every page shows data private to the signed-in person.
const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
