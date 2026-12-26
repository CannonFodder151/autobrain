import { defineConfig } from 'vite'

export default defineConfig({
  root: 'src',
  publicDir: '../public',
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: {
      input: {
        main: 'src/index.html',
        customer: 'src/customer/index.html',
        workshop: 'src/workshop/index.html',
        workshops: 'src/workshops/index.html',
        appointments: 'src/appointments/index.html',
        operations: 'src/operations/index.html',
      },
    },
  },
  server: {
    port: 3000,
    open: true,
  },
})