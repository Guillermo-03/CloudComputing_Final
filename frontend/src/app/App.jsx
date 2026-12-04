import { useState } from 'react'
import { createHashRouter, RouterProvider } from 'react-router-dom'
import { AuthProvider } from '../auth/AuthContext.jsx'
import { AddPiecePage } from '../closet/AddPiecePage.jsx'
import { ClosetPage } from '../closet/ClosetPage.jsx'
import { ItemPage } from '../closet/ItemPage.jsx'
import { SavedPage } from '../outfits/SavedPage.jsx'
import { TodayPage } from '../outfits/TodayPage.jsx'
import { GarmentDefs } from '../ui/GarmentArt.jsx'
import { ToastProvider } from '../ui/Toast.jsx'
import { Landing } from './Landing.jsx'
import { NotFound } from './NotFound.jsx'
import { RequireAuth } from './RequireAuth.jsx'
import { Shell } from './Shell.jsx'
import { ThemeProvider } from './theme.jsx'

const routes = [
  { path: '/', element: <Landing /> },
  {
    element: (
      <RequireAuth>
        <Shell />
      </RequireAuth>
    ),
    children: [
      { path: '/closet', element: <ClosetPage /> },
      { path: '/closet/add', element: <AddPiecePage /> },
      { path: '/items/:id', element: <ItemPage /> },
      { path: '/today', element: <TodayPage /> },
      { path: '/saved', element: <SavedPage /> },
    ],
  },
  { path: '*', element: <NotFound /> },
]

export function App({ auth, initialAuthError = null }) {
  const [router] = useState(() => createHashRouter(routes))
  return (
    <ThemeProvider>
      <AuthProvider auth={auth} initialError={initialAuthError}>
        <ToastProvider>
          <GarmentDefs />
          <RouterProvider router={router} />
        </ToastProvider>
      </AuthProvider>
    </ThemeProvider>
  )
}
