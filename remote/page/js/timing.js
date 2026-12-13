// Every duration and count the scripts wait for, in one place (milliseconds unless named).
export const TIMING = {
  // A change is shown at once and stored together with the others of
  // that moment.
  saveDelay: 350,
  // 11.5: a search starts by itself this long after the last key.
  searchDelay: 300,
  searchMinimumLength: 2,
  // The state: asked for at this pace while no event stream stands or the frame did not answer,
  // rarely while a stream stands.
  pollWithoutStream: 4000,
  pollWithStream: 10000,
  // The frame is in the same network: a state that takes longer than this will not come.
  stateTimeout: 6000,
  streamRetry: 60000,
  // Section 13: after this many unanswered requests in a row the page says so.
  failuresUntilNotice: 3,
  requestTimeout: 15000,
  // A description comes from the frame in the same network: the widgets wait for it without
  // places to tap, so a frame that does not answer is a problem after this, not after 15 s.
  describeTimeout: 6000,
  // The service waits 4 s for the networks and up to 30 s for a search of a plugin.
  scanTimeout: 20000,
  searchTimeout: 35000,
  // The check of an own feed runs the data part like a search: it fetches the address once.
  checkTimeout: 35000,
  // A search the frame was too busy for (two others at a time) is asked once more after this.
  searchBusyRetry: 2000,
  // 14.4: a connection that is not there after 30 s has failed. Meanwhile the state is asked often.
  wifiConnectTimeout: 30000,
  wifiConnectPoll: 2000,
  // An upload is given up when nothing more is sent for this long, or when the frame, having
  // the whole file, does not answer (it shrinks a photo for up to 180 s).
  uploadStall: 30000,
  uploadAnswer: 200000,
  noticeDuration: 4000,
  // How long "… schaltet sich aus" stays, and how long the page waits for a restarted frame.
  shutdownMessage: 8000,
  restartLimit: 180000,
  // The clock shown under "Allgemein" is drawn anew at this pace.
  clockTick: 20000,
  // The time the code on the frame is valid still is counted down at this pace.
  pairingTick: 1000,
  stepperRepeatDelay: 450,
  stepperRepeatInterval: 110,
  // Thumbnails are loaded when they come this close to the visible part of the grid.
  lazyMargin: "400px",
  photoPageSize: 500,
  // The most ids one request for deleting or captioning photos may name (MAX_IDS of the service).
  photoBatch: 1000,
  // The texts of a language that could not be loaded are asked for again after this.
  textsRetry: 5000,
};
