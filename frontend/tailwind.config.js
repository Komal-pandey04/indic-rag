const v = (n) => `rgb(var(--${n}) / <alpha-value>)`;
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: v("bg"), surface: v("surface"), subtle: v("subtle"), line: v("line"),
        ink: v("ink"), muted: v("muted"), brand: v("brand"), "brand-ink": v("brand-ink"),
        "brand-soft": v("brand-soft"), warn: v("warn"), "warn-soft": v("warn-soft"), ok: v("ok"),
      },
      boxShadow: { card: "0 1px 2px rgb(15 27 61 / .06), 0 4px 16px rgb(15 27 61 / .06)" },
    },
  },
  plugins: [],
};
