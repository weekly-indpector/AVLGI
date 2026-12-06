import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [unreadCount, setUnreadCount] = useState(0);

  const refreshUnread = useCallback(async () => {
    try {
      const res = await api.getNotifications();
      setUnreadCount(res.unread_count || 0);
    } catch {
      // ignore when unauthenticated
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem('avlgi_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await api.me();
      setUser(res.user);
      await refreshUnread();
    } catch {
      localStorage.removeItem('avlgi_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [refreshUnread]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (email, password) => {
    const res = await api.login({ email, password });
    localStorage.setItem('avlgi_token', res.token);
    setUser(res.user);
    await refreshUnread();
    return res.user;
  };

  const logout = () => {
    localStorage.removeItem('avlgi_token');
    setUser(null);
    setUnreadCount(0);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        loading,
        unreadCount,
        setUnreadCount,
        refreshUser,
        refreshUnread,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
