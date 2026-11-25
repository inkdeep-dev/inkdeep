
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
				// Fantasy Mode Colors (editorial charcoal + antique gold)
				fantasy: {
					bg: '#0b0a0f',
					surface: '#191417',
					accent: '#c9a86a',
					primary: '#c9a86a',
					primaryStrong: '#8a6f3c',
					secondary: '#a8a2b8',
					text: '#f1e9dc',
					textMuted: '#a8a2b8'
				},
				// Fun Mode Colors (warm parchment, same restrained structure)
				fun: {
					bg: '#f7f2e7',
					surface: '#fffdf8',
					accent: '#8a5a12',
					primary: '#a06a16',
					primaryStrong: '#7a4d0b',
					secondary: '#6b6255',
					text: '#3b342c',
					textMuted: '#6b6255'
				}
			},
			backgroundImage: {
				'fantasy-gradient':
					'linear-gradient(160deg, #0b0a0f 0%, #14101a 45%, #0d0b12 100%)',
				'fun-gradient': 'linear-gradient(160deg, #faf6ee 0%, #f3ead9 55%, #ece0c9 100%)',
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
				'dice-pop': 'dice-pop 0.35s ease-out',
				'scene-in': 'scene-in 900ms ease-out'
			}
		}
	},
	plugins: [require("tailwindcss-animate")],
} satisfies Config;
