/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      boxShadow: {
        panel: "0 16px 44px rgba(15, 23, 42, 0.12)",
      },
    },
  },
  plugins: [],
};
