import React, { useEffect } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import OnboardingWelcome from '@/components/onboarding/OnboardingWelcome';
import { useOnboardingStore } from '@/stores/onboardingStore';

/**
 * Main layout component with sidebar and content area
 */
const Layout: React.FC = () => {
  const {
    hasInitialized,
    isLoading,
    isCompleted,
    fetchProgress,
    startPolling,
    stopPolling
  } = useOnboardingStore();

  // Fetch onboarding progress on mount
  useEffect(() => {
    if (!hasInitialized && !isLoading) {
      fetchProgress();
    }
  }, [hasInitialized, isLoading, fetchProgress]);

  // Start polling when onboarding is not completed
  useEffect(() => {
    if (hasInitialized && !isCompleted) {
      startPolling();
    }

    // Cleanup on unmount or when completed
    return () => {
      stopPolling();
    };
  }, [hasInitialized, isCompleted, startPolling, stopPolling]);

  return (
    <div className="nova-deep-space h-screen overflow-hidden font-sans antialiased relative">
      <div className="nova-grid-overlay absolute inset-0 pointer-events-none" />
      <div className="nova-aurora absolute inset-0 pointer-events-none overflow-hidden">
        <span className="nova-aurora-orb nova-aurora-orb-1" />
        <span className="nova-aurora-orb nova-aurora-orb-2" />
        <span className="nova-aurora-orb nova-aurora-orb-3" />
      </div>
      <div className="flex h-full w-full relative z-10">
        {/* Sidebar Navigation */}
        <Sidebar />

        {/* Main Content */}
        <div className="flex-1 min-w-0 h-full flex flex-col relative nova-content-shell">
          <Outlet />
        </div>
      </div>

      {/* Onboarding Welcome Modal */}
      <OnboardingWelcome />
    </div>
  );
};

export default Layout;
