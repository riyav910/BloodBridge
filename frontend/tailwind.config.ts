/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f0f7f7',
          100: '#d7ecec',
          200: '#b1d8d9',
          500: '#1f7a7e',
          600: '#166064',
          700: '#134d50',
          900: '#0d3133',
        },
        clinical: {
          slate: '#0f172a',
          surface: '#f8fafb',
          border: '#e2e8ed',
          muted: '#64748b',
        },
        urgent: {
          50: '#fef2f2',
          100: '#fee2e2',
          600: '#b91c1c',
          700: '#991b1b',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        soft: '0 1px 3px rgba(15, 23, 42, 0.04), 0 1px 2px rgba(15, 23, 42, 0.06)',
        card: '0 4px 16px rgba(15, 23, 42, 0.05)',
      },
    },
  },
  plugins: [],
};
