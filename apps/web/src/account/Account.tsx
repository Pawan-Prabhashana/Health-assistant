import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { api } from '../api/client';
import { changeCaller, useAppointments, useCaller, useConfig } from '../api/queries';
import type { Appointment } from '../api/types';
import { explain } from '../lib/errors';
import { appointmentDate } from '../lib/format';
import { useConversation } from '../state/conversation';
import { useDialogs } from '../state/dialogs';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Field } from '../ui/Field';
import styles from './account.module.css';

const STATUS: Record<Appointment['status'], string> = {
  scheduled: 'Booked',
  completed: 'Done',
  cancelled: 'Cancelled',
  no_show: 'Missed',
};

export function Account() {
  const client = useQueryClient();
  const close = useDialogs((state) => state.close);
  const openThread = useConversation((state) => state.open);
  const patient = useCaller().data?.patient;
  const [name, setName] = useState(patient?.full_name ?? '');
  const [erasing, setErasing] = useState(false);

  const leave = (): void => {
    close();
    openThread(null);
    changeCaller(client, { kind: 'none', patient: null });
  };
  const rename = useMutation({
    mutationFn: () => api.rename(name),
    onSuccess: (updated) => {
      changeCaller(client, { kind: 'patient', patient: updated });
    },
  });
  const signOut = useMutation({ mutationFn: api.signOut, onSuccess: leave });
  const erase = useMutation({ mutationFn: api.eraseAccount, onSuccess: leave });

  if (!patient) {
    return null;
  }

  if (erasing) {
    return (
      <Dialog title="Delete your data?" onClose={close}>
        <div className={styles.form}>
          <p>
            This removes your patient record, appointments, and conversations from this assistant.
            It cannot be undone.
          </p>
          {erase.isError && <p role="alert">{explain(erase.error)}</p>}
          <div className={styles.actions}>
            <Button
              look="danger"
              disabled={erase.isPending}
              onClick={() => {
                erase.mutate();
              }}
            >
              Delete my data
            </Button>
            <Button
              look="quiet"
              onClick={() => {
                setErasing(false);
              }}
            >
              Keep my data
            </Button>
          </div>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog title="Your account" onClose={close}>
      <div className={styles.form}>
        <Appointments />
        <form
          className={styles.inline}
          onSubmit={(event) => {
            event.preventDefault();
            rename.mutate();
          }}
        >
          <Field
            label="Full name"
            autoComplete="name"
            maxLength={200}
            value={name}
            error={rename.isError ? explain(rename.error) : null}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          <Button
            look="quiet"
            type="submit"
            disabled={rename.isPending || name.trim() === '' || name === patient.full_name}
          >
            Save
          </Button>
        </form>
        <dl className={styles.facts}>
          <div>
            <dt>Phone</dt>
            <dd>{patient.phone}</dd>
          </div>
          <div>
            <dt>Patient ID</dt>
            <dd>{patient.mrn}</dd>
          </div>
        </dl>
        {signOut.isError && <p role="alert">{explain(signOut.error)}</p>}
        <div className={styles.actions}>
          <Button
            look="quiet"
            disabled={signOut.isPending}
            onClick={() => {
              signOut.mutate();
            }}
          >
            Sign out
          </Button>
          <button
            type="button"
            className={styles.link}
            onClick={() => {
              setErasing(true);
            }}
          >
            Delete my data
          </button>
        </div>
      </div>
    </Dialog>
  );
}

function Appointments() {
  const appointments = useAppointments(true);
  const zone = useConfig().data?.hospital_timezone ?? 'Asia/Colombo';
  const items = [...(appointments.data ?? [])].sort((a, b) =>
    b.scheduled_for.localeCompare(a.scheduled_for),
  );

  return (
    <section>
      <h3>Appointments</h3>
      {appointments.isError ? (
        <p role="alert">{explain(appointments.error)}</p>
      ) : appointments.isPending ? (
        <p>Loading…</p>
      ) : items.length === 0 ? (
        <p>None on record. Book at reception or by phone.</p>
      ) : (
        <ul className={styles.appointments}>
          {items.map((item) => {
            const { day, month, when } = appointmentDate(item.scheduled_for, zone);
            return (
              <li key={item.id} data-status={item.status}>
                <span className={styles.date}>
                  <strong>{day}</strong>
                  {month}
                </span>
                <span className={styles.what}>
                  <strong>{item.department}</strong>
                  {when}
                </span>
                <span>{STATUS[item.status]}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
