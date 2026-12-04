import { Routes, Route, Navigate } from 'react-router-dom'
import CustomerPortal from './pages/CustomerPortal'
import OwnerLayout from './pages/owner/OwnerLayout'
import Login from './pages/owner/Login'
import Signup from './pages/owner/Signup'
import Overview from './pages/owner/Overview'
import Orders from './pages/owner/Orders'
import Approvals from './pages/owner/Approvals'
import Production from './pages/owner/Production'
import Inventory from './pages/owner/Inventory'
import Pricing from './pages/owner/Pricing'
import Customers from './pages/owner/Customers'
import Payments from './pages/owner/Payments'
import Analytics from './pages/owner/Analytics'
import Activity from './pages/owner/Activity'
import OwnerShopProfile from './pages/owner/ShopProfile'
import Employees from './pages/owner/Employees'
import MyQR from './pages/owner/MyQR'
import ShopPage from './pages/ShopPage'
import { Landing, CustomerLogin, CustomerRegister } from './pages/customer/CustomerAuth'
import CustomerLayout from './pages/customer/CustomerLayout'
import Home from './pages/customer/Home'
import { Explore, ShopProfile } from './pages/customer/Shops'
import { ChatList, ChatRoom } from './pages/customer/Chats'
import MyOrders from './pages/customer/Orders'
import Profile from './pages/customer/Profile'

export default function App() {
  return (
    <Routes>
      {/* Customer marketplace */}
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<CustomerLogin />} />
      <Route path="/register" element={<CustomerRegister />} />
      <Route path="/app" element={<CustomerLayout />}>
        <Route index element={<Home />} />
        <Route path="shops" element={<Explore />} />
        <Route path="shops/:slug" element={<ShopProfile />} />
        <Route path="chats" element={<ChatList />} />
        <Route path="chats/:code" element={<ChatRoom />} />
        <Route path="orders" element={<MyOrders />} />
        <Route path="profile" element={<Profile />} />
      </Route>
      {/* Guest ordering via a shop's shared link (no account needed) */}
      <Route path="/guest" element={<CustomerPortal />} />
      {/* Public shop ordering page (opened by each shop's QR code) */}
      <Route path="/shop/:slug" element={<ShopPage />} />
      <Route path="/shop/:slug/r/:ref" element={<ShopPage />} />
      <Route path="/owner/login" element={<Login />} />
      <Route path="/owner/signup" element={<Signup />} />
      <Route path="/owner" element={<OwnerLayout />}>
        <Route index element={<Overview />} />
        <Route path="orders" element={<Orders />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="production" element={<Production />} />
        <Route path="inventory" element={<Inventory />} />
        <Route path="pricing" element={<Pricing />} />
        <Route path="customers" element={<Customers />} />
        <Route path="payments" element={<Payments />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="activity" element={<Activity />} />
        <Route path="profile" element={<OwnerShopProfile />} />
        <Route path="employees" element={<Employees />} />
        <Route path="qr" element={<MyQR />} />
      </Route>
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  )
}
