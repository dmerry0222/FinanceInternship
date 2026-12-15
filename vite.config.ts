import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' so the built site works from any GitHub Pages path (user.github.io/repo-name/).
export default defineConfig({ plugins: [react()], base: './' })
