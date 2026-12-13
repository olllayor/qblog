/** @type {import('tailwindcss').Config} */
module.exports = {
	content: ['./templates/**/*.html', './icons.py', './app.py', './static/**/*.js'],
	darkMode: 'class',
	theme: {
		extend: {
			fontFamily: {
				serif: ['Newsreader', 'Georgia', 'serif'],
			},
		},
	},
	plugins: [],
};
