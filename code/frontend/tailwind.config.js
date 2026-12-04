module.exports = {
  content: ["./app/**/*.{js,jsx}", "./lib/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        accent: {
          50: "#eef3f8",
          100: "#dce6f0",
          600: "#3c618a",
          700: "#2a4d77",
          800: "#213d60",
        },
      },
      fontFamily: {
        sans: ["Inter", '"Segoe UI"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
}
