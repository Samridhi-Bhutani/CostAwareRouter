/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          900: '#0B132B',
          800: '#1C2541',
          700: '#233256',
          600: '#3A506B',
        },
        slate: {
          850: '#151E2E'
        },
        fintech: {
          teal: '#00A896',
          cyan: '#028090',
          amber: '#F0A500',
          emerald: '#10B981',
          rose: '#EF4444',
          blue: '#2563EB',
          indigo: '#4F46E5',
          gold: '#D97706'
        }
      }
    },
  },
  plugins: [],
}
