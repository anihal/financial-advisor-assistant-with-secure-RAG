/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // Goldman-inspired dark navy palette
        navy: {
          950: '#03080f',
          900: '#060e1c',
          800: '#09142a',
          700: '#0d1c38',
          600: '#122347',
          500: '#182e5e',
        },
        // Interactive blue (close to GS primary brand blue)
        accent: {
          DEFAULT: '#1a56db',
          hover:   '#1648c8',
          muted:   '#0f2f6e',
          subtle:  '#091d44',
        },
        // Status colors
        status: {
          ready:      '#00b386',
          processing: '#f59e0b',
          error:      '#dc2626',
          pending:    '#6b7280',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.625rem', { lineHeight: '0.875rem' }],
      },
      animation: {
        'fade-in': 'fadeIn 0.2s ease-out',
        'pulse-slow': 'pulse 1.8s cubic-bezier(0.4,0,0.6,1) infinite',
      },
      keyframes: {
        fadeIn: {
          '0%':   { opacity: '0', transform: 'translateY(4px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
    },
  },
  plugins: [],
};
