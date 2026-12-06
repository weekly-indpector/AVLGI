/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        plum: {
          50: '#FAF5F8',
          100: '#F4EAF0',
          200: '#E8D5E1',
          300: '#D4B2C7',
          400: '#B884A4',
          500: '#9A5B82',
          600: '#7D3E66',
          700: '#6B214A',
          800: '#581C3E',
          900: '#451632',
        },
        sage: {
          50: '#F4F7F5',
          100: '#E5EDE8',
          600: '#3E6B56',
          700: '#2E5442',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
