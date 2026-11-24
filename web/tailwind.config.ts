
import type { Config } from "tailwindcss";

export default {
	darkMode: ["class"],
	content: [
		"./pages/**/*.{ts,tsx}",
		"./components/**/*.{ts,tsx}",
		"./app/**/*.{ts,tsx}",
		"./src/**/*.{ts,tsx}",
	],
	prefix: "",
	theme: {
		container: {
			center: true,
			padding: '2rem',
			screens: {
				'2xl': '1400px'
			}
		},
		extend: {
			colors: {
				border: 'hsl(var(--border))',
				input: 'hsl(var(--input))',
				ring: 'hsl(var(--ring))',
				background: 'hsl(var(--background))',
				foreground: 'hsl(var(--foreground))',
				primary: {
					DEFAULT: 'hsl(var(--primary))',
					foreground: 'hsl(var(--primary-foreground))'
				},
				secondary: {
					DEFAULT: 'hsl(var(--secondary))',
					foreground: 'hsl(var(--secondary-foreground))'
				},
				destructive: {
					DEFAULT: 'hsl(var(--destructive))',
					foreground: 'hsl(var(--destructive-foreground))'
				},
				muted: {
					DEFAULT: 'hsl(var(--muted))',
					foreground: 'hsl(var(--muted-foreground))'
				},
				accent: {
					DEFAULT: 'hsl(var(--accent))',
					foreground: 'hsl(var(--accent-foreground))'
				},
				popover: {
					DEFAULT: 'hsl(var(--popover))',
					foreground: 'hsl(var(--popover-foreground))'
				},
				card: {
					DEFAULT: 'hsl(var(--card))',
					foreground: 'hsl(var(--card-foreground))'
				},
				sidebar: {
					DEFAULT: 'hsl(var(--sidebar-background))',
					foreground: 'hsl(var(--sidebar-foreground))',
					primary: 'hsl(var(--sidebar-primary))',
					'primary-foreground': 'hsl(var(--sidebar-primary-foreground))',
					accent: 'hsl(var(--sidebar-accent))',
					'accent-foreground': 'hsl(var(--sidebar-accent-foreground))',
					border: 'hsl(var(--sidebar-border))',
					ring: 'hsl(var(--sidebar-ring))'
				},
				// Fantasy Mode Colors
				fantasy: {
					bg: '#0a0a0f',
					surface: '#1a1a2e',
					accent: '#16213e',
					primary: '#8b5cf6',
					// Darker violet reserved for filled controls: white text on the
					// primary hue is only 4.23:1, just under WCAG AA.
					primaryStrong: '#6d28d9',
					secondary: '#fbbf24',
					text: '#e5e7eb',
					textMuted: '#9ca3af'
				},
				// Fun Mode Colors
				fun: {
					bg: '#fef3c7',
					surface: '#ffffff',
					accent: '#fbbf24',
					primary: '#f59e0b',
					// Amber dark enough for white label text (5.02:1); the primary
					// hue itself only reaches 2.1:1 against white.
					primaryStrong: '#b45309',
					secondary: '#ec4899',
					text: '#374151',
					textMuted: '#6b7280'
				}
			},
			backgroundImage: {
				'fantasy-gradient': 'linear-gradient(135deg, #0a0a0f 0%, #1a1a2e 50%, #16213e 100%)',
				'fun-gradient': 'linear-gradient(135deg, #fef3c7 0%, #fde68a 50%, #fbbf24 100%)',
			},
			borderRadius: {
				lg: 'var(--radius)',
				md: 'calc(var(--radius) - 2px)',
				sm: 'calc(var(--radius) - 4px)'
			},
			keyframes: {
				'accordion-down': {
					from: {
						height: '0'
					},
					to: {
						height: 'var(--radix-accordion-content-height)'
					}
				},
				'accordion-up': {
					from: {
						height: 'var(--radix-accordion-content-height)'
					},
					to: {
						height: '0'
					}
				},
				'fade-in': {
					from: {
						opacity: '0',
						transform: 'translateY(10px)'
					},
					to: {
						opacity: '1',
						transform: 'translateY(0)'
					}
				},
				'pulse-glow': {
					'0%, 100%': {
						boxShadow: '0 0 20px rgba(139, 92, 246, 0.5)'
					},
					'50%': {
						boxShadow: '0 0 30px rgba(139, 92, 246, 0.8)'
					}
				},
				'dice-pop': {
					from: {
						opacity: '0',
						transform: 'scale(0.6) rotate(-8deg)'
					},
					to: {
						opacity: '1',
						transform: 'scale(1) rotate(0deg)'
					}
				},
				'scene-in': {
					from: { opacity: '0' },
					to: { opacity: '1' }
				}
			},
			animation: {
				'accordion-down': 'accordion-down 0.2s ease-out',
				'accordion-up': 'accordion-up 0.2s ease-out',
				'fade-in': 'fade-in 0.5s ease-out',
				'pulse-glow': 'pulse-glow 2s ease-in-out infinite',
				'dice-pop': 'dice-pop 0.35s ease-out',
				'scene-in': 'scene-in 900ms ease-out'
			}
		}
	},
	plugins: [require("tailwindcss-animate")],
} satisfies Config;
