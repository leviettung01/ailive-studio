/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Be Vietnam Pro"', 'Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        studio: {
          bg: '#080A0F',
          panel: '#10141D',
          card: '#151B27',
          elevated: '#1B2333',
          border: '#232C40',
          borderHover: '#33405C',
        },
      },
      keyframes: {
        marquee: {
          '0%': { transform: 'translateX(0%)' },
          '100%': { transform: 'translateX(-50%)' },
        },
        equalizer: {
          '0%, 100%': { transform: 'scaleY(0.25)' },
          '50%': { transform: 'scaleY(1)' },
        },
        fadeSlideUp: {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        pulseGlow: {
          '0%, 100%': { boxShadow: '0 0 0 0 rgba(244, 63, 94, 0.45)' },
          '50%': { boxShadow: '0 0 0 8px rgba(244, 63, 94, 0)' },
        },
      },
      animation: {
        marquee: 'marquee 18s linear infinite',
        eq1: 'equalizer 0.6s ease-in-out infinite',
        eq2: 'equalizer 0.5s ease-in-out 0.15s infinite',
        eq3: 'equalizer 0.7s ease-in-out 0.08s infinite',
        eq4: 'equalizer 0.55s ease-in-out 0.22s infinite',
        fadeSlideUp: 'fadeSlideUp 0.22s ease-out forwards',
        pulseGlow: 'pulseGlow 1.8s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
