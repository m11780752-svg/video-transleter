import React from 'react';

// Dark theme configuration with purple accents
// These CSS variables are defined in index.css
export const theme = {
  palette: {
    mode: 'dark',
    primary: {
      main: '#9b59b6', // Purple accent
    },
    secondary: {
      main: '#607d8b', // Charcoal/Blue-Gray
    },
    background: {
      default: '#0a0a0a',
      paper: '#1e1e1e',
    },
    text: {
      primary: '#ffffff',
      secondary: '#666666',
    },
  },
  borderColor: '#333333',
  textColor: '#ffffff',
};

// Container component - wraps content with max-width
export function Container({ children, maxWidth = 'lg', className = '', ...props }) {
  const widthClasses = {
    sm: 'max-w-3xl',
    md: 'max-w-5xl',
    lg: 'max-w-7xl',
    xl: 'max-w-[1400px]',
    full: 'max-w-full',
  };
  return (
    <div className={`mx-auto px-4 sm:px-6 lg:px-8 ${widthClasses[maxWidth] || widthClasses.lg} ${className}`} {...props}>
      {children}
    </div>
  );
}

// Card component
export function Card({ children, className = '', maxWidth, ...props }) {
  const widthClasses = {
    sm: 'max-w-3xl',
    md: 'max-w-5xl',
    lg: 'max-w-7xl',
    xl: 'max-w-[1400px]',
    full: 'max-w-full',
  };
  return (
    <div className={`card p-6 ${widthClasses[maxWidth] || ''} ${className}`} {...props}>
      {children}
    </div>
  );
}

// Text component
export function Text({ children, small = false, className = '', ...props }) {
  return (
    <p className={`${small ? 'text-sm' : ''} ${className}`} {...props}>
      {children}
    </p>
  );
}

// Button component
export function Button({ children, variant = 'primary', small = false, outline = false, disabled = false, className = '', onClick, type = 'button', ...props }) {
  const baseClasses = 'font-medium rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-offset-gray-900';
  const sizeClasses = small ? 'px-3 py-1.5 text-sm' : 'px-4 py-2';
  const variantClasses = outline
    ? 'border border-gray-600 text-white hover:bg-gray-800 focus:ring-gray-600'
    : variant === 'primary'
      ? 'bg-purple-600 text-white hover:bg-purple-700 focus:ring-purple-500'
      : variant === 'destructive'
        ? 'bg-red-600 text-white hover:bg-red-700 focus:ring-red-500'
        : 'bg-gray-700 text-white hover:bg-gray-600 focus:ring-gray-500';
  const disabledClasses = disabled ? 'opacity-50 cursor-not-allowed' : '';
  
  return (
    <button
      type={type}
      className={`${baseClasses} ${sizeClasses} ${variantClasses} ${disabledClasses} ${className}`}
      onClick={onClick}
      disabled={disabled}
      {...props}
    >
      {children}
    </button>
  );
}

// Input component
export function Input({ className = '', id, ...props }) {
  return (
    <input
      className={`w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent ${className}`}
      id={id}
      {...props}
    />
  );
}

// Select component
export function Select({ children, className = '', placeholder, multiple, onValueChange, ...props }) {
  return (
    <select
      className={`w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent ${className}`}
      multiple={multiple}
      onChange={(e) => {
        if (multiple) {
          const values = Array.from(e.target.selectedOptions).map(opt => opt.value);
          onValueChange?.(values);
        } else {
          onValueChange?.(e.target.value);
        }
      }}
      {...props}
    >
      {placeholder && <option value="" disabled selected>{placeholder}</option>}
      {children}
    </select>
  );
}

// Option component
export function Option({ children, value, ...props }) {
  return <option value={value} {...props}>{children}</option>;
}

// Progress component
export function Progress({ value = 0, className = '', ...props }) {
  return (
    <div className={`w-full h-2 bg-gray-700 rounded-full overflow-hidden ${className}`} {...props}>
      <div
        className="h-full bg-purple-600 transition-all duration-300"
        style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
      />
    </div>
  );
}

// Alert component
export function Alert({ children, variant = 'destructive', className = '', ...props }) {
  const variantClasses = variant === 'success'
    ? 'bg-green-900/30 border-green-700 text-green-300'
    : 'bg-red-900/30 border-red-700 text-red-300';
  return (
    <div className={`p-4 rounded-lg border ${variantClasses} ${className}`} {...props}>
      {children}
    </div>
  );
}

// Image component (placeholder)
export function Image({ src, alt = '', className = '', ...props }) {
  return (
    <img src={src} alt={alt} className={`max-w-full h-auto ${className}`} {...props} />
  );
}

export default theme;