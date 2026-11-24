import React, { forwardRef } from 'react'

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'ghost'
export type ButtonSize = 'small' | 'medium' | 'large'

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  isLoading?: boolean
  children?: React.ReactNode
}

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    'bg-[#FF2E63] text-white hover:bg-[#E01E53] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none font-bold',
  secondary:
    'bg-[#0A0A0A] text-white hover:bg-neutral-800 border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#FFE600] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none font-bold',
  outline:
    'bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] hover:bg-[#0A0A0A] hover:text-white shadow-[2px_2px_0px_0px_#0A0A0A] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none font-bold',
  ghost:
    'bg-transparent text-[#0A0A0A] hover:bg-black/5 active:bg-black/10 border-2 border-transparent font-bold',
}

const sizeStyles: Record<ButtonSize, string> = {
  small: 'px-3.5 py-1.5 text-xs rounded-md gap-1.5 tracking-tight',
  medium: 'px-5 py-2.5 text-sm rounded-lg gap-2 tracking-tight',
  large: 'px-7 py-3.5 text-base rounded-xl gap-2.5 tracking-tight',
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = 'primary',
      size = 'medium',
      isLoading = false,
      disabled = false,
      className = '',
      children,
      type = 'button',
      ...props
    },
    ref
  ) => {
    const baseStyles =
      'inline-flex items-center justify-center font-sans transition-all duration-150 select-none cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] focus-visible:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed disabled:pointer-events-none'

    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || isLoading}
        className={`${baseStyles} ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
        {...props}
      >
        {isLoading && (
          <svg
            className="animate-spin -ml-1 mr-2 h-4 w-4 text-current"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            aria-hidden="true"
          >
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
            />
          </svg>
        )}
        {children}
      </button>
    )
  }
)

Button.displayName = 'Button'

export default Button
