import React from "react";
import { motion } from "framer-motion";
import { CheckCheck } from "lucide-react";

export interface UserMessageProps {
  id: string;
  text: string;
  timestamp: Date;
}

export function UserMessage({ text, timestamp }: UserMessageProps) {
  const formattedTime = new Date(timestamp).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 6, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.18, ease: "easeOut" }}
      className="flex flex-col items-end w-full"
    >
      <div className="flex items-start justify-end max-w-[88%] sm:max-w-[82%]">
        <div className="rounded-2xl rounded-br-sm px-4 py-2.5 text-[13.5px] bg-neutral-950 dark:bg-white text-white dark:text-neutral-950 font-normal break-words leading-relaxed shadow-[0_2px_8px_rgba(0,0,0,0.08)] selection:bg-white/20 dark:selection:bg-neutral-900/20">
          {text}
        </div>
      </div>
      <div className="flex items-center gap-1.5 text-[10px] text-neutral-400 dark:text-neutral-500 font-mono mt-1 mr-1 select-none">
        <span>{formattedTime}</span>
        <CheckCheck className="h-3 w-3 text-emerald-500" aria-label="Delivered" />
      </div>
    </motion.div>
  );
}

export default UserMessage;
