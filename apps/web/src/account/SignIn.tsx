import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { api } from '../api/client';
import { changeCaller } from '../api/queries';
import type { Patient } from '../api/types';
import { explain } from '../lib/errors';
import { useDialogs } from '../state/dialogs';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Field } from '../ui/Field';
import styles from './account.module.css';

// The name a record gets when someone signs in for the first time.
const UNNAMED = 'Guest patient';

/** Phone number, then the six-digit code, then a name if the hospital has none. */
export function SignIn() {
  const client = useQueryClient();
  const { close, afterSignIn } = useDialogs();
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [name, setName] = useState('');

  const finish = (patient: Patient): void => {
    changeCaller(client, { kind: 'patient', patient });
    close();
    afterSignIn?.();
  };

  const sendCode = useMutation({ mutationFn: () => api.sendCode(phone) });
  const verify = useMutation({
    mutationFn: () => api.verifyCode(phone, code),
    onSuccess: (patient) => {
      if (patient.full_name !== UNNAMED) {
        finish(patient);
      }
    },
  });
  const rename = useMutation({ mutationFn: () => api.rename(name), onSuccess: finish });

  const submit = (action: () => void) => (event: FormEvent) => {
    event.preventDefault();
    action();
  };

  if (verify.data !== undefined) {
    const patient = verify.data;
    return (
      <Dialog
        title="What should we call you?"
        onClose={() => {
          finish(patient);
        }}
      >
        <form
          className={styles.form}
          onSubmit={submit(() => {
            rename.mutate();
          })}
        >
          <Field
            label="Full name"
            autoComplete="name"
            autoFocus
            required
            maxLength={200}
            value={name}
            error={rename.isError ? explain(rename.error) : null}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          <Button type="submit" disabled={rename.isPending || name.trim() === ''}>
            Save name
          </Button>
        </form>
      </Dialog>
    );
  }

  if (sendCode.data !== undefined) {
    const { demo_code: demoCode, expires_in: expiresIn } = sendCode.data;
    return (
      <Dialog title="Enter your code" onClose={close}>
        <form
          className={styles.form}
          onSubmit={submit(() => {
            verify.mutate();
          })}
        >
          {demoCode ? (
            <p className={styles.demo}>
              Demo: your code is <strong>{demoCode}</strong>. A real hospital would send it by SMS.
            </p>
          ) : (
            <p>
              We sent a 6-digit code to {phone}. It works for {Math.round(expiresIn / 60)} minutes.
            </p>
          )}
          <Field
            label="6-digit code"
            className={styles.code ?? ''}
            inputMode="numeric"
            autoComplete="one-time-code"
            autoFocus
            required
            maxLength={6}
            value={code}
            error={verify.isError ? explain(verify.error) : null}
            onChange={(event) => {
              setCode(event.target.value.replace(/\D/g, ''));
            }}
          />
          <Button type="submit" disabled={verify.isPending || code.length !== 6}>
            {verify.isPending ? 'Signing in…' : 'Sign in'}
          </Button>
          <button
            type="button"
            className={styles.link}
            onClick={() => {
              setCode('');
              verify.reset();
              sendCode.reset();
            }}
          >
            Use another number or get a new code
          </button>
        </form>
      </Dialog>
    );
  }

  return (
    <Dialog title="Sign in" onClose={close}>
      <form
        className={styles.form}
        onSubmit={submit(() => {
          sendCode.mutate();
        })}
      >
        <p>Use the phone number registered at the hospital. We will send you a code.</p>
        <Field
          label="Phone number"
          type="tel"
          autoComplete="tel"
          autoFocus
          required
          placeholder="077 123 4567"
          value={phone}
          error={
            sendCode.isError
              ? sendCode.error.message.includes('validation')
                ? 'Enter a valid phone number, such as 077 123 4567.'
                : explain(sendCode.error)
              : null
          }
          onChange={(event) => {
            setPhone(event.target.value);
          }}
        />
        <Button type="submit" disabled={sendCode.isPending || phone.trim() === ''}>
          {sendCode.isPending ? 'Sending…' : 'Send code'}
        </Button>
      </form>
    </Dialog>
  );
}
