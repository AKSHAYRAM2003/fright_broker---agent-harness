"use client";

import React from "react";

export const ModalsAndToast: React.FC = () => {
  return (
    <>
      <div id="hr-toast" role="status">
        <span
          style={
            {
              display: "inline-flex",
              width: "8px",
              height: "8px",
              borderRadius: "50%",
              background: "#d59566",
            } as React.CSSProperties
          }
        ></span>
        <span id="hr-toast-msg">
        </span>
      </div>
    </>
  );
};
