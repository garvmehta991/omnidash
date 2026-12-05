/**
 * OmniDash Centralized Reactive State Store (OmniStore)
 * Features immutable state snapshots, action dispatching, subscriber notifications,
 * and BroadcastChannel cross-tab synchronization.
 */

(function () {
  const initialState = {
    route: window.location.pathname,
    activeModal: null,
    reader: {
      isOpen: false,
      file: null,
      currentPage: 1,
      totalPages: 1,
      isZen: false,
    },
    timer: {
      status: 'idle',
      mode: 'stopwatch',
      presetId: null,
      label: 'Stopwatch',
    },
    sync: {
      gdriveStatus: 'idle',
      lastSynced: null,
    },
  };

  let state = Object.freeze({ ...initialState });
  const subscribers = new Set();
  let channel = null;
  const tabId = 'tab_' + Math.random().toString(36).slice(2, 9);

  try {
    if (typeof BroadcastChannel !== 'undefined') {
      channel = new BroadcastChannel('omnidash_state_v1');
      channel.onmessage = (event) => {
        const { type, payload, originTab } = event.data || {};
        if (type && originTab !== tabId) {
          internalDispatch(type, payload, false);
        }
      };
    }
  } catch (e) {
    console.warn('[OmniStore] BroadcastChannel disabled:', e);
  }

  function reducers(currentState, action, payload) {
    switch (action) {
      case 'SET_ROUTE':
        return { ...currentState, route: payload };

      case 'SET_ACTIVE_MODAL':
        return { ...currentState, activeModal: payload || null };

      case 'READER_OPEN':
        return {
          ...currentState,
          activeModal: 'reader',
          reader: {
            ...currentState.reader,
            isOpen: true,
            file: payload.file || null,
            currentPage: payload.currentPage || 1,
            totalPages: payload.totalPages || 1,
            isZen: !!payload.isZen,
          },
        };

      case 'READER_CLOSE':
        return {
          ...currentState,
          activeModal: currentState.activeModal === 'reader' ? null : currentState.activeModal,
          reader: {
            ...currentState.reader,
            isOpen: false,
            file: null,
          },
        };

      case 'READER_PAGE_CHANGE':
        return {
          ...currentState,
          reader: {
            ...currentState.reader,
            currentPage: payload.currentPage || 1,
            totalPages: payload.totalPages || currentState.reader.totalPages,
          },
        };

      case 'READER_ZEN_TOGGLE':
        return {
          ...currentState,
          reader: {
            ...currentState.reader,
            isZen: !!payload,
          },
        };

      case 'TIMER_STATE_SYNC':
        return {
          ...currentState,
          timer: {
            ...currentState.timer,
            ...payload,
          },
        };

      case 'SYNC_STATUS_UPDATE':
        return {
          ...currentState,
          sync: {
            ...currentState.sync,
            ...payload,
          },
        };

      default:
        return currentState;
    }
  }

  function internalDispatch(action, payload, broadcast = true) {
    const prevState = state;
    const nextState = Object.freeze(reducers(state, action, payload));
    if (nextState !== prevState) {
      state = nextState;
      notifySubscribers(prevState, nextState);
      if (broadcast && channel) {
        try {
          channel.postMessage({ type: action, payload, originTab: tabId });
        } catch (e) {}
      }
    }
  }

  function notifySubscribers(prev, next) {
    subscribers.forEach((sub) => {
      try {
        sub(next, prev);
      } catch (err) {
        console.error('[OmniStore] Subscription error:', err);
      }
    });
  }

  function dispatch(action, payload) {
    internalDispatch(action, payload, true);
  }

  function getState() {
    return state;
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') return () => {};
    subscribers.add(listener);
    return () => {
      subscribers.delete(listener);
    };
  }

  window.OmniStore = {
    getState,
    dispatch,
    subscribe,
    tabId,
  };
})();
