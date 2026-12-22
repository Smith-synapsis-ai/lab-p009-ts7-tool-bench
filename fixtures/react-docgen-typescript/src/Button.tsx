import type { ReactElement } from 'react';

export interface ButtonProps {
  /** Text on the button. */
  label: string;
  size?: 'small' | 'large';
}

/** A plain button. */
export const Button = ({ label, size = 'small' }: ButtonProps): ReactElement => (
  <button className={size}>{label}</button>
);
