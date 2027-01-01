import React from 'react'
import ReactDOM from 'react-dom/client'
import axios from 'axios'
import App from './App.jsx'
import './index.css'

axios.interceptors.request.use((config) => {
  try {
    const raw = localStorage.getItem('careerUser')
    if (raw) {
      const parsed = JSON.parse(raw)
      if (parsed?.token) {
        config.headers = config.headers || {}
        config.headers.Authorization = `Bearer ${parsed.token}`
      }
    }
  } catch {
    // Ignore malformed localStorage state
  }
  return config
})

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
